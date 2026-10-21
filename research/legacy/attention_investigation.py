"""Observed-prefix transformer experiment; each SECTION is embedded in the notebook.

Run from the project directory. This helper is deliberately self-contained so its
normalization, historical-label availability and evaluation are inspectable.
"""
# SECTION attention_setup
from pathlib import Path
import sys, json, hashlib, time, sqlite3, math, copy
from datetime import datetime, timezone

ATT_ROOT = Path.cwd()
if not (ATT_ROOT/'attention_protocol.json').exists():
    ATT_ROOT = ATT_ROOT.parent if (ATT_ROOT.parent/'attention_protocol.json').exists() else Path(__file__).resolve().parents[1]
for att_directory in [ATT_ROOT/'.vendor_torch', ATT_ROOT/'.vendor', ATT_ROOT.parent/'_archive/earlier_projects/Taxi_Journey_POC/.vendor']:
    sys.path.insert(0, str(att_directory))
import numpy as np
import pandas as pd
import torch
from torch import nn
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import NearestNeighbors
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.isotonic import IsotonicRegression
from threadpoolctl import threadpool_limits
import joblib
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
from IPython.display import display, Markdown

ATT_P = json.loads((ATT_ROOT/'attention_protocol.json').read_text())
ATT_BASE = json.loads((ATT_ROOT/'protocol.json').read_text())
ATT_FEATURES = ATT_BASE['portable_features'] + ['elapsed_min']
ATT_Q = np.asarray(ATT_BASE['quantile_levels'])
ATT_MASS = np.diff(np.r_[0, (ATT_Q[:-1]+ATT_Q[1:])/2, 1])
ATT_OUT = ATT_ROOT/'outputs/attention'
ATT_FIG = ATT_OUT/'figures'
for att_directory in [ATT_OUT, ATT_FIG, ATT_OUT/'models', ATT_OUT/'issued']:
    att_directory.mkdir(parents=True, exist_ok=True)
torch.set_num_threads(ATT_P['torch_cpu_threads'])
torch.use_deterministic_algorithms(True)
ATT_START = time.perf_counter()
ATT_COLOURS = dict(zip(ATT_P['models'], ['#48545e','#2471a3','#bb7b19','#8a4b95']))
ATT_TOKEN_NAMES = ['along-goal displacement (km)', 'across-goal displacement (km)',
                   'distance to goal (km)', 'segment speed (km/h)',
                   'observation age (seconds)', 'observation time (minutes)']

def att_slug(value):
    return value.replace(' ', '_').replace("'", '_').replace('+', 'plus')

def att_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def att_json(path, value):
    path.write_text(json.dumps(value, indent=2, default=str), encoding='utf-8')

def att_hash(identifier):
    return int.from_bytes(hashlib.blake2b(str(identifier).encode(), digest_size=8).digest(), 'big')

def att_figure(name):
    plt.gcf().savefig(ATT_FIG/(name+'.png'), bbox_inches='tight', dpi=145)
    plt.show()
    plt.close()

def att_interpret(text):
    display(Markdown('**Interpretation.** '+text))

att_input_hashes = {'protocol':att_digest(ATT_ROOT/'attention_protocol.json'),
                   'code':att_digest(ATT_ROOT/'helpers/attention_investigation.py')}
display(pd.DataFrame({'Setting':['Model inputs','Learned outcomes','Historical memory','Evidence status'],
    'Definition':['Past GPS on a 60-second grid, supplied endpoint and own-hour weather',
    'Remaining time to recorded segment endpoint; no future path as an input',
    'Earlier completed source fitting journeys; no Xi’an labels',
    'Previously inspected periods; exploratory, three initialization seeds']}))

# SECTION attention_data
att_frames, att_sequences, att_masks, att_data_audit = [], [], [], []
att_trip_tables = {}
for att_city in ATT_P['source_cities']+[ATT_P['target_city']]:
    att_name = att_slug(att_city)
    att_trip_path = ATT_ROOT/'data/final'/(att_name+'_trips.parquet')
    att_checkpoint_path = ATT_ROOT/'data/adaptive'/(att_name+'_checkpoints.parquet')
    att_input_hashes[att_name+'_trips'] = att_digest(att_trip_path)
    att_input_hashes[att_name+'_checkpoints'] = att_digest(att_checkpoint_path)
    att_journeys = pd.read_parquet(att_trip_path)
    att_trip_tables[att_city] = att_journeys
    att_available = pd.read_parquet(att_checkpoint_path).set_index(['trip_id','elapsed_min'])
    att_city_rows, att_city_seq, att_city_mask = [], [], []
    att_rejected = 0
    for att_trip in att_journeys.itertuples():
        # The endpoint is an assumed supplied destination. Only the prefix is read
        # for movement. The complete duration is retained separately as a label.
        att_xy = np.column_stack([att_trip.x, att_trip.y])
        att_times = np.asarray(att_trip.times)
        att_axis = att_xy[-1]-att_xy[0]
        att_axis = att_axis/max(np.linalg.norm(att_axis), 1)
        att_perp = np.array([-att_axis[1], att_axis[0]])
        for att_minute in ATT_P['checkpoints_minutes']:
            if (att_trip.trip_id, att_minute) not in att_available.index:
                continue
            att_grid = np.arange(0, att_minute*60+1, ATT_P['sampling_seconds'])
            att_idx = np.searchsorted(att_times, att_grid, side='right')-1
            if (att_idx<0).any():
                att_rejected += 1
                continue
            att_age = att_grid-att_times[att_idx]
            if att_age.max()>ATT_P['maximum_observation_age_seconds'] or len(np.unique(att_idx))<3:
                att_rejected += 1
                continue
            att_past = att_xy[att_idx]
            att_dt = np.diff(att_times[att_idx])
            att_distance = np.linalg.norm(np.diff(att_past, axis=0), axis=1)
            att_speed = np.r_[0., np.divide(3.6*att_distance, att_dt,
                out=np.zeros_like(att_dt, dtype=float), where=att_dt>0)]
            att_relative = (att_past-att_xy[0])/1000
            att_tokens = np.column_stack([att_relative@att_axis, att_relative@att_perp,
                np.linalg.norm(att_xy[-1]-att_past,axis=1)/1000,
                att_speed, att_age, att_times[att_idx]/60])
            # Zero padding is identified by its mask, never treated as stationary GPS.
            att_padded = np.zeros((9, len(ATT_TOKEN_NAMES)), dtype=np.float32)
            att_padded[:len(att_tokens)] = att_tokens
            att_valid = np.arange(9)<len(att_tokens)
            att_record = att_available.loc[(att_trip.trip_id, att_minute)].to_dict()
            att_record.update(trip_id=att_trip.trip_id, elapsed_min=att_minute,
                completion_utc=att_trip.start_utc+pd.Timedelta(minutes=att_trip.duration_min),
                archive_cutoff_utc=(att_trip.start_local+pd.Timedelta(minutes=att_minute)).normalize().tz_convert('UTC'),
                full_prefix_max_observation_s=int(att_times[att_idx].max()),
                full_prefix_max_age_s=float(att_age.max()))
            att_city_rows.append(att_record)
            att_city_seq.append(att_padded)
            att_city_mask.append(att_valid)
    att_frame = pd.DataFrame(att_city_rows)
    # Sample whole source journeys by an outcome-independent hash, then keep every
    # qualifying checkpoint of the chosen journey. No Xi’an rows fit any model.
    att_train_ids = att_frame.loc[att_frame.split=='train','trip_id'].unique()
    att_chosen = set(sorted(att_train_ids,key=att_hash)[:ATT_P['training_journeys_per_city_maximum']])
    att_frame['attention_fit'] = (att_frame.split=='train') & att_frame.trip_id.isin(att_chosen) & (att_city!=ATT_P['target_city'])
    att_counts = att_frame.loc[att_frame.split=='test'].groupby('trip_id').elapsed_min.nunique()
    att_paired = set(att_counts.loc[att_counts==3].index)
    att_frame['attention_test'] = (att_frame.split=='test') & att_frame.trip_id.isin(att_paired)
    att_data_audit.append({'city':att_city,'full_prefix_rejections':att_rejected,
        'fitting_journeys':len(att_chosen) if att_city!=ATT_P['target_city'] else 0,
        'fitting_states':int(att_frame.attention_fit.sum()),'paired_test_journeys':len(att_paired),
        'calibration_states':int((att_frame.split=='calibration').sum())})
    att_frames.append(att_frame)
    att_sequences.extend(att_city_seq)
    att_masks.extend(att_city_mask)
    print('Sequence adapter:',att_city,len(att_frame),'states',flush=True)

att_records = pd.concat(att_frames, ignore_index=True)
att_raw_sequence = np.asarray(att_sequences,dtype=np.float32)
att_valid_mask = np.asarray(att_masks,dtype=bool)
att_fit_idx = np.flatnonzero(att_records.attention_fit)
att_cal_idx = np.flatnonzero((att_records.split=='calibration') & att_records.city.isin(ATT_P['source_cities']))
att_test_idx = np.flatnonzero(att_records.attention_test)
att_used_idx = np.r_[att_fit_idx,att_cal_idx,att_test_idx]
assert not att_records.duplicated(['trip_id','elapsed_min']).any()
assert ATT_P['target_city'] not in set(att_records.iloc[att_fit_idx].city)
assert (att_records.full_prefix_max_observation_s<=att_records.elapsed_min*60).all()
att_token_scaler = StandardScaler().fit(att_raw_sequence[att_fit_idx][att_valid_mask[att_fit_idx]])
att_context_scaler = StandardScaler().fit(att_records.iloc[att_fit_idx][ATT_FEATURES])
att_sequence = att_token_scaler.transform(att_raw_sequence.reshape(-1,6)).reshape(att_raw_sequence.shape).astype(np.float32)
att_sequence[~att_valid_mask] = 0
att_context = att_context_scaler.transform(att_records[ATT_FEATURES]).astype(np.float32)
att_sequence = np.clip(att_sequence,-10,10)
att_context = np.clip(att_context,-10,10)
joblib.dump({'tokens':att_token_scaler,'context':att_context_scaler,
    'fit_trip_ids':sorted(set(att_records.iloc[att_fit_idx].trip_id))},ATT_OUT/'models/normalization.joblib')
pd.DataFrame(att_data_audit).to_csv(ATT_OUT/'cohort_audit.csv',index=False)
att_records.iloc[att_used_idx][['city','trip_id','split','elapsed_min','attention_fit',
    'attention_test','prediction_utc','completion_utc','full_prefix_max_observation_s',
    'full_prefix_max_age_s']].to_parquet(ATT_OUT/'cohort_membership.parquet',index=False)
display(pd.DataFrame(att_data_audit))

# SECTION attention_memory
# Retrieve by observable features, never by the query journey's actual outcome.
# Whole-day archive cutoffs deliberately exclude same-day completed trips.
att_neighbors = np.full((len(att_records),ATT_P['historical_neighbors']),-1,dtype=np.int32)
att_memory_log = []
att_retrieval_start = time.perf_counter()
att_query_groups = att_records.iloc[att_used_idx].groupby(['city','day','elapsed_min'],sort=True)
for (att_city,att_day,att_minute),att_group in att_query_groups:
    att_cutoff = att_group.archive_cutoff_utc.iloc[0]
    att_pool = att_records.iloc[att_fit_idx]
    att_pool = att_pool.loc[(att_pool.elapsed_min==att_minute) & (att_pool.completion_utc<att_cutoff)]
    if att_city!=ATT_P['target_city']:
        att_pool = att_pool.loc[att_pool.city==att_city]
    # The cap is selected using IDs, independent of outcomes, before neighbor search.
    att_candidates = np.array(sorted(att_pool.index,key=lambda i:att_hash(att_records.at[i,'trip_id']))[:ATT_P['archive_candidates_maximum']],dtype=int)
    att_query_idx = att_group.index.to_numpy()
    if len(att_candidates):
        with threadpool_limits(limits=1):
            att_search = NearestNeighbors(n_neighbors=min(ATT_P['historical_neighbors'],len(att_candidates)),algorithm='brute').fit(att_context[att_candidates])
            att_distance,att_local = att_search.kneighbors(att_context[att_query_idx])
        att_found = att_candidates[att_local]
        att_neighbors[att_query_idx,:att_found.shape[1]] = att_found
        assert (att_records.iloc[att_found.ravel()].completion_utc<att_cutoff).all()
        assert not np.any(att_records.iloc[att_found.ravel()].trip_id.to_numpy().reshape(att_found.shape)==att_group.trip_id.to_numpy()[:,None])
    att_memory_log.append({'city':att_city,'day':att_day,'checkpoint_min':att_minute,
        'query_states':len(att_group),'eligible_candidates':len(att_pool),'searched_candidates':len(att_candidates),
        'archive_cutoff_utc':att_cutoff})
att_retrieval_seconds = time.perf_counter()-att_retrieval_start
pd.DataFrame(att_memory_log).to_csv(ATT_OUT/'retrieval_audit.csv',index=False)
np.save(ATT_OUT/'retrieved_state_indices.npy',att_neighbors[att_used_idx])
# Memory keys contain each historical OBSERVED prefix and observable context.
# Values also include its completed label. The label never participates in kNN.
att_memory_keys = np.column_stack([att_sequence.reshape(len(att_records),-1),att_valid_mask,
                                  att_context]).astype(np.float32)
att_history_outcome = (att_records.remaining_min.to_numpy()/57).astype(np.float32)
att_memory_keys_tensor = torch.from_numpy(att_memory_keys)
att_history_outcome_tensor = torch.from_numpy(att_history_outcome)
att_sequence_tensor = torch.from_numpy(att_sequence)
att_context_tensor = torch.from_numpy(att_context)
att_mask_tensor = torch.from_numpy(att_valid_mask)
att_label_tensor = torch.tensor(att_records.remaining_min.to_numpy()/57,dtype=torch.float32)
att_counts = att_records.iloc[att_fit_idx].groupby('trip_id').elapsed_min.transform('count')
att_city_counts = att_records.iloc[att_fit_idx].groupby('city').trip_id.nunique()
att_weight = np.zeros(len(att_records),dtype=np.float32)
att_weight[att_fit_idx] = 1/att_counts.to_numpy()/att_records.iloc[att_fit_idx].city.map(att_city_counts).to_numpy()
att_weight[att_fit_idx] /= att_weight[att_fit_idx].mean()
att_weight_tensor = torch.from_numpy(att_weight)
display(pd.DataFrame(att_memory_log).groupby('city')[['query_states','searched_candidates']].agg({'query_states':'sum','searched_candidates':'mean'}).round(1))
att_interpret(f'Retrieval took {att_retrieval_seconds:.2f} seconds for {len(att_used_idx):,} fitting/calibration/test states, including index construction. Source queries search their own city; Xi’an searches earlier source cities using portable features. This is historical pattern retrieval, not a live traffic feed or a claim that different cities share streets.')

# SECTION attention_models
class PrefixArrivalTransformer(nn.Module):
    """One temporal encoder and an optional completed-journey fusion branch.

    Every token is already observed at issuance; bidirectional attention WITHIN
    that prefix is legitimate. Padded tokens are masked. No future tokens exist.
    """
    def __init__(self,history='none'):
        super().__init__()
        self.history = history
        width = ATT_P['hidden_dimension']
        self.token_projection = nn.Linear(6,width)
        self.positions = nn.Parameter(torch.zeros(1,9,width))
        nn.init.normal_(self.positions,std=.02)
        layer = nn.TransformerEncoderLayer(width,ATT_P['attention_heads'],width*2,
            dropout=ATT_P['dropout'],batch_first=True,activation='gelu')
        self.temporal_encoder = nn.TransformerEncoder(layer,ATT_P['transformer_layers'],enable_nested_tensor=False)
        self.context_projection = nn.Sequential(nn.Linear(len(ATT_FEATURES),width),nn.GELU())
        if history!='none':
            self.memory_key = nn.Sequential(nn.Linear(att_memory_keys.shape[1],width),nn.GELU())
            self.memory_value = nn.Sequential(nn.Linear(att_memory_keys.shape[1]+1,width),nn.GELU())
            if history=='attention':
                self.history_attention = nn.MultiheadAttention(width,ATT_P['attention_heads'],dropout=ATT_P['dropout'],batch_first=True)
        self.head = nn.Sequential(nn.Linear(width*(3 if history!='none' else 2),64),nn.GELU(),nn.Linear(64,len(ATT_Q)))

    def forward(self,sequence,valid,context,memory_keys=None,memory_y=None,memory_valid=None,explain=False):
        encoded = self.temporal_encoder(self.token_projection(sequence)+self.positions,src_key_padding_mask=~valid)
        # Last observed grid token summarizes the whole observed prefix.
        last = valid.sum(1)-1
        trajectory = encoded[torch.arange(len(sequence)),last]
        current_context = self.context_projection(context)
        components = [trajectory,current_context]
        weights = None
        if self.history!='none':
            keys = self.memory_key(memory_keys)
            values = self.memory_value(torch.cat([memory_keys,memory_y[:,:,None]],dim=2))
            empty = ~memory_valid.any(1)
            safe_valid = memory_valid.clone()
            safe_valid[empty,0] = True  # Avoid an all-masked softmax; zero below.
            if self.history=='attention':
                history,weights = self.history_attention((trajectory+current_context)[:,None,:],
                    keys,values,key_padding_mask=~safe_valid,need_weights=explain)
                history = history[:,0]
            else:
                weights = memory_valid.float()/memory_valid.sum(1,keepdim=True).clamp(min=1)
                history = (values*weights[:,:,None]).sum(1)
                weights = weights[:,None,:]
            history = history.masked_fill(empty[:,None],0)
            if weights is not None:
                weights = weights.masked_fill(empty[:,None,None],0)
            components.append(history)
        # Thirteen independently trained quantiles; sorting is reported separately.
        return self.head(torch.cat(components,dim=1)),weights

def att_batch(indices,history):
    indices = np.asarray(indices)
    basic = [att_sequence_tensor[indices],att_mask_tensor[indices],att_context_tensor[indices]]
    if history=='none':
        return basic
    neighbors = att_neighbors[indices]
    valid = torch.from_numpy(neighbors>=0)
    safe = np.maximum(neighbors,0)
    keys = att_memory_keys_tensor[safe]*valid[:,:,None]
    outcomes = att_history_outcome_tensor[safe]*valid
    return basic+[keys,outcomes,valid]

def att_predict(model,indices):
    parts=[]
    model.eval()
    with torch.no_grad():
        for start in range(0,len(indices),ATT_P['batch_size']):
            idx=indices[start:start+ATT_P['batch_size']]
            raw,_=model(*att_batch(idx,model.history))
            parts.append(raw.numpy()*57)
    raw=np.vstack(parts)
    cap=60-att_records.iloc[indices].elapsed_min.to_numpy()
    values=np.sort(np.clip(raw,0,cap[:,None]),axis=1)
    return values,float(np.any(np.diff(raw,axis=1)<0,axis=1).mean())

def att_pinball(raw,target):
    residual=target[:,None]-raw
    quantiles=torch.tensor(ATT_Q,dtype=raw.dtype)
    return torch.maximum(quantiles*residual,(quantiles-1)*residual).mean(1)

# SECTION attention_training
att_training_log=[]
att_models={}
att_training_costs=[]
att_model_hashes={}
# The tree control uses the same sampled source IDs, checkpoints and city/journey weights.
att_tree_start=time.perf_counter()
att_trees=[]
with threadpool_limits(limits=1):
    for att_quantile in ATT_Q:
        att_tree=HistGradientBoostingRegressor(loss='quantile',quantile=float(att_quantile),
            max_iter=ATT_BASE['boosting_iterations'],max_leaf_nodes=ATT_BASE['maximum_leaf_nodes'],
            min_samples_leaf=ATT_BASE['minimum_samples_leaf'],learning_rate=.08,
            l2_regularization=1,early_stopping=False,random_state=ATT_P['seeds'][0])
        att_tree.fit(att_records.iloc[att_fit_idx][ATT_FEATURES],att_records.iloc[att_fit_idx].remaining_min,
            sample_weight=att_weight[att_fit_idx])
        att_trees.append(att_tree)
att_tree_seconds=time.perf_counter()-att_tree_start
joblib.dump(att_trees,ATT_OUT/'models/checkpoint_trees.joblib')
att_model_hashes['checkpoint_trees.joblib']=att_digest(ATT_OUT/'models/checkpoint_trees.joblib')
att_training_costs.append({'model':'Checkpoint trees','seed':ATT_P['seeds'][0],
    'training_seconds':att_tree_seconds,'parameters':None})
for att_history,att_label in [('none','Prefix transformer'),('uniform','Transformer + uniform history'),
                              ('attention','Transformer + history attention')]:
    for att_seed in ATT_P['seeds']:
        torch.manual_seed(att_seed)
        att_rng=np.random.default_rng(att_seed)
        att_model=PrefixArrivalTransformer(att_history)
        att_optimizer=torch.optim.AdamW(att_model.parameters(),lr=ATT_P['learning_rate'],weight_decay=ATT_P['weight_decay'])
        att_started=time.perf_counter()
        for att_epoch in range(ATT_P['epochs']):
            att_model.train()
            att_order=att_rng.permutation(att_fit_idx)
            att_loss_sum=0.
            for att_begin in range(0,len(att_order),ATT_P['batch_size']):
                att_idx=att_order[att_begin:att_begin+ATT_P['batch_size']]
                att_optimizer.zero_grad(set_to_none=True)
                att_raw,_=att_model(*att_batch(att_idx,att_history))
                att_losses=att_pinball(att_raw,att_label_tensor[att_idx])
                att_loss=(att_losses*att_weight_tensor[att_idx]).mean()
                att_loss.backward()
                torch.nn.utils.clip_grad_norm_(att_model.parameters(),ATT_P['gradient_clip'])
                att_optimizer.step()
                att_loss_sum+=float(att_loss.detach())*len(att_idx)
            att_training_log.append({'model':att_label,'seed':att_seed,'epoch':att_epoch+1,
                'weighted_pinball_min':57*att_loss_sum/len(att_fit_idx)})
            print(att_label,'seed',att_seed,'epoch',att_epoch+1,
                'pinball',round(att_training_log[-1]['weighted_pinball_min'],4),flush=True)
        att_training_seconds=time.perf_counter()-att_started
        att_model.eval()
        att_filename=att_slug(att_label)+'_'+str(att_seed)+'.pt'
        torch.save(att_model.state_dict(),ATT_OUT/'models'/att_filename)
        att_model_hashes[att_filename]=att_digest(ATT_OUT/'models'/att_filename)
        att_models[(att_label,att_seed)]=att_model
        att_training_costs.append({'model':att_label,'seed':att_seed,'training_seconds':att_training_seconds,
            'parameters':sum(parameter.numel() for parameter in att_model.parameters())})
pd.DataFrame(att_training_log).to_csv(ATT_OUT/'training_history.csv',index=False)
pd.DataFrame(att_training_costs).to_csv(ATT_OUT/'training_costs.csv',index=False)
att_json(ATT_OUT/'source_model_freeze.json',{'input_sha256':att_input_hashes,'model_sha256':att_model_hashes,
    'target_labels_used':False,'epochs_fixed_without_test_selection':True,
    'torch_version':torch.__version__,'source_fitting_states':len(att_fit_idx),
    'source_fitting_journeys':att_records.iloc[att_fit_idx].trip_id.nunique()})
display(pd.DataFrame(att_training_costs).round(2))

# SECTION attention_evaluation
def att_forecast_values(indices,values):
    records=att_records.iloc[indices].reset_index(drop=True)
    masses=np.broadcast_to(ATT_MASS,values.shape)
    y=records.remaining_min.to_numpy()
    cumulative=masses.cumsum(1)
    median=(cumulative>=.5).argmax(1)
    low=(cumulative>=.1).argmax(1)
    high=(cumulative>=.9).argmax(1)
    rows=np.arange(len(values))
    result=records[['city','trip_id','day','elapsed_min','prediction_utc','duration_min','remaining_min']].copy()
    result['eta_min']=values[rows,median]
    result['low_raw']=values[rows,low]
    result['high_raw']=values[rows,high]
    result['prob_raw']=(masses*(values<=13-records.elapsed_min.to_numpy()[:,None])).sum(1)
    result['event_observed']=(records.duration_min<=13).astype(int)
    # Exact CRPS for a finite distribution: E|X-y| - 0.5 E|X-X'|.
    pair=np.abs(values[:,:,None]-values[:,None,:])
    result['CRPS_min']=(masses*np.abs(values-y[:,None])).sum(1)-.5*(pair*masses[:,:,None]*masses[:,None,:]).sum((1,2))
    return result

def att_calibrate(calibration,test):
    score=np.maximum.reduce([calibration.low_raw.to_numpy()-calibration.remaining_min.to_numpy(),
        calibration.remaining_min.to_numpy()-calibration.high_raw.to_numpy(),np.zeros(len(calibration))])
    expansion=float(np.quantile(score,min(1,np.ceil((len(score)+1)*.8)/len(score)),method='higher'))
    isotonic=IsotonicRegression(out_of_bounds='clip').fit(calibration.prob_raw,calibration.event_observed)
    test=test.copy()
    test['low']=np.maximum(0,test.low_raw-expansion)
    test['high']=np.minimum(60-test.elapsed_min,test.high_raw+expansion)
    test['prob']=isotonic.predict(test.prob_raw)
    return test,expansion,isotonic

def att_score(result):
    if len(result)==0:
        return {'journeys':0}
    selected=result.loc[result.prob>=.8-1e-12]
    return {'journeys':len(result),'MAE_min':float(np.abs(result.eta_min-result.remaining_min).mean()),
        'CRPS_min':float(result.CRPS_min.mean()),
        'coverage_80':float(result.remaining_min.between(result.low,result.high).mean()),
        'width_min':float((result.high-result.low).mean()),
        'Brier':float(((result.prob-result.event_observed)**2).mean()),'selected':len(selected),
        'promised':float(selected.prob.mean()),'observed':float(selected.event_observed.mean()),
        'promise_gap':float(selected.prob.mean()-selected.event_observed.mean())}

att_eval_models=[('Checkpoint trees',ATT_P['seeds'][0],None)]+[(label,seed,model) for (label,seed),model in att_models.items()]
att_results={}
att_calibrations={}
att_score_rows=[]
att_issued_hashes={}
att_inference_costs=[]
for att_label,att_seed,att_model in att_eval_models:
    att_infer_start=time.perf_counter()
    if att_model is None:
        with threadpool_limits(limits=1):
            att_cal_raw=np.column_stack([tree.predict(att_records.iloc[att_cal_idx][ATT_FEATURES]) for tree in att_trees])
            att_test_raw=np.column_stack([tree.predict(att_records.iloc[att_test_idx][ATT_FEATURES]) for tree in att_trees])
        att_cal_values=np.sort(np.clip(att_cal_raw,0,(60-att_records.iloc[att_cal_idx].elapsed_min.to_numpy())[:,None]),axis=1)
        att_test_values=np.sort(np.clip(att_test_raw,0,(60-att_records.iloc[att_test_idx].elapsed_min.to_numpy())[:,None]),axis=1)
        att_crossing=float(np.any(np.diff(att_test_raw,axis=1)<0,axis=1).mean())
    else:
        att_cal_values,_=att_predict(att_model,att_cal_idx)
        att_test_values,att_crossing=att_predict(att_model,att_test_idx)
    att_infer_seconds=time.perf_counter()-att_infer_start
    att_cal_frame=att_forecast_values(att_cal_idx,att_cal_values)
    att_raw_frame=att_forecast_values(att_test_idx,att_test_values)
    att_all=[]
    for att_minute in ATT_P['checkpoints_minutes']:
        att_cal_part=att_cal_frame.loc[att_cal_frame.elapsed_min==att_minute]
        att_test_part=att_raw_frame.loc[att_raw_frame.elapsed_min==att_minute]
        att_adjusted,att_expansion,att_isotonic=att_calibrate(att_cal_part,att_test_part)
        att_calibrations[(att_label,att_seed,att_minute)]=(att_expansion,att_isotonic)
        att_all.append(att_adjusted)
    att_scored=pd.concat(att_all).sort_index()
    att_results[(att_label,att_seed)]=att_scored
    att_stem=att_slug(att_label)+'_'+str(att_seed)
    # Freeze outcome-free forecasts before saving the separate evaluation join.
    att_issued=att_scored.drop(columns=['duration_min','remaining_min','event_observed','CRPS_min'])
    att_issued_path=ATT_OUT/'issued'/(att_stem+'.parquet')
    att_issued.to_parquet(att_issued_path,index=False)
    att_issued_hashes[att_issued_path.name]=att_digest(att_issued_path)
    np.savez_compressed(ATT_OUT/'issued'/(att_stem+'_atoms.npz'),
        trip_id=att_records.iloc[att_test_idx].trip_id.to_numpy(dtype=str),
        checkpoint=att_records.iloc[att_test_idx].elapsed_min.to_numpy(),
        times=att_test_values,probabilities=np.broadcast_to(ATT_MASS,att_test_values.shape))
    att_scored.to_parquet(ATT_OUT/(att_stem+'_scored.parquet'),index=False)
    for (att_city,att_minute),att_group in att_scored.groupby(['city','elapsed_min']):
        for att_scope in ['All paired journeys','Long journeys (total >=23 min)']:
            att_subset=att_group if att_scope=='All paired journeys' else att_group.loc[att_group.duration_min>=23]
            att_score_rows.append({'city':att_city,'checkpoint_min':att_minute,'model':att_label,'seed':att_seed,
                'scope':att_scope,'quantile_crossing_rate':att_crossing,**att_score(att_subset)})
    att_inference_costs.append({'model':att_label,'seed':att_seed,'calibration_and_test_states':len(att_cal_idx)+len(att_test_idx),
        'forward_seconds':att_infer_seconds,'forward_ms_per_state':1000*att_infer_seconds/(len(att_cal_idx)+len(att_test_idx)),
        'retrieval_included':False})
att_metrics=pd.DataFrame(att_score_rows)
att_metrics.to_csv(ATT_OUT/'metrics.csv',index=False)
pd.DataFrame(att_inference_costs).to_csv(ATT_OUT/'inference_costs.csv',index=False)
joblib.dump(att_calibrations,ATT_OUT/'models/source_calibrators.joblib')
# Paired differences use the SAME city/day/whole journey and initialization seed.
# Day bootstrap describes these observed days; it does not rerun model fitting.
att_daily=[]
att_effects=[]
att_reference=att_results[('Checkpoint trees',ATT_P['seeds'][0])]
for (att_label,att_seed),att_candidate in att_results.items():
    if att_label=='Checkpoint trees':
        continue
    att_paired=att_candidate.merge(att_reference[['trip_id','elapsed_min','eta_min']],
        on=['trip_id','elapsed_min'],validate='one_to_one',suffixes=('','_tree'))
    att_paired['paired_MAE_delta']=np.abs(att_paired.eta_min-att_paired.remaining_min)-np.abs(att_paired.eta_min_tree-att_paired.remaining_min)
    att_days=att_paired.groupby(['city','elapsed_min','day']).paired_MAE_delta.agg(['sum','count']).reset_index()
    att_days['model']=att_label
    att_days['seed']=att_seed
    att_daily.append(att_days)
    for (att_city,att_minute),att_group in att_days.groupby(['city','elapsed_min']):
        att_rng=np.random.default_rng(63810)
        att_draw=att_rng.integers(0,len(att_group),size=(2000,len(att_group)))
        att_delta=att_group['sum'].to_numpy()[att_draw].sum(1)/att_group['count'].to_numpy()[att_draw].sum(1)
        att_effects.append({'city':att_city,'checkpoint_min':att_minute,'model':att_label,'seed':att_seed,
            'days':len(att_group),'MAE_delta_min':att_group['sum'].sum()/att_group['count'].sum(),
            'day_resample_low':float(np.quantile(att_delta,.025)),'day_resample_high':float(np.quantile(att_delta,.975))})
pd.concat(att_daily).to_csv(ATT_OUT/'paired_daily_effects.csv',index=False)
pd.DataFrame(att_effects).to_csv(ATT_OUT/'paired_day_intervals.csv',index=False)
display(att_metrics.loc[(att_metrics.city==ATT_P['target_city']) & (att_metrics.scope=='All paired journeys')]
    .groupby(['model','checkpoint_min'])[['MAE_min','CRPS_min','coverage_80','width_min','Brier']].mean().round(4))

# SECTION attention_figures
att_history_table=pd.DataFrame(att_training_log)
fig,axes=plt.subplots(1,2,figsize=(12,4.8))
for att_label in ATT_P['models'][1:]:
    for att_seed in ATT_P['seeds']:
        att_line=att_history_table.loc[(att_history_table.model==att_label)&(att_history_table.seed==att_seed)]
        axes[0].plot(att_line.epoch,att_line.weighted_pinball_min,color=ATT_COLOURS[att_label],alpha=.35,lw=1)
    att_line=att_history_table.loc[att_history_table.model==att_label].groupby('epoch').weighted_pinball_min.mean()
    axes[0].plot(att_line.index,att_line,color=ATT_COLOURS[att_label],lw=2,label=att_label)
att_audit=pd.DataFrame(att_data_audit)
axes[1].barh(att_audit.city,att_audit.paired_test_journeys,color='#b6c9d5')
for att_i,att_n in enumerate(att_audit.paired_test_journeys):
    axes[1].text(att_n,att_i,f' {att_n:,}',va='center')
axes[1].set_xlim(0,att_audit.paired_test_journeys.max()*1.2)
axes[0].set(xlabel='Fixed training epoch',ylabel='Weighted training pinball loss (minutes)',title='Optimization over three initialization seeds')
axes[0].legend(fontsize=9)
axes[1].set(xlabel='Same test journeys at 3, 5 and 8 minutes',title='Paired evaluation population')
att_figure('27_attention_training_and_population')
att_interpret('Thin lines show individual seeds; thick lines show their mean. Falling training loss indicates optimization, not better held-out prediction. The right panel counts journeys rather than counting the same journey three times. Source cities with few surviving long trajectories have limited evidence.')

att_target_table=att_metrics.loc[(att_metrics.city==ATT_P['target_city'])&(att_metrics.scope=='All paired journeys')]
fig,axes=plt.subplots(2,2,figsize=(12,9))
for att_label in ATT_P['models']:
    att_group=att_target_table.loc[att_target_table.model==att_label]
    for att_ax,att_col,att_title,att_ylabel in zip(axes.flat,['MAE_min','CRPS_min','coverage_80','Brier'],
        ['Remaining-time accuracy','Raw distribution quality','Source-calibrated intervals','One fixed arrival deadline'],
        ['Mean absolute error (minutes)','CRPS (minutes; lower is better)','80% interval coverage','Brier score (lower is better)']):
        att_stats=att_group.groupby('checkpoint_min')[att_col].agg(['mean','min','max'])
        att_ax.plot(att_stats.index,att_stats['mean'],marker='o',color=ATT_COLOURS[att_label],label=att_label)
        att_ax.fill_between(att_stats.index,att_stats['min'],att_stats['max'],alpha=.12,color=ATT_COLOURS[att_label])
        att_ax.set(xlabel='Elapsed journey time (minutes)',ylabel=att_ylabel,title=att_title,xticks=[3,5,8])
axes[1,0].axhline(.8,ls='--',color='#28343b')
axes[1,0].set_ylim(0,1)
axes[1,0].yaxis.set_major_formatter(PercentFormatter(1))
axes[0,0].legend(fontsize=9)
att_figure('28_attention_fourth_city_metrics')
att_interpret('All curves follow the same Xi’an journeys. Bands show the minimum–maximum of three initializations, not confidence intervals; the tree control is deterministic. Coverage near 80% should be considered together with interval width. The deadline stays start + 13 minutes at every checkpoint. Later remaining times are shorter, so the countdown control below is needed before attributing improvement to new observations.')

fig,axes=plt.subplots(1,2,figsize=(12,5))
att_long_table=att_metrics.loc[(att_metrics.city==ATT_P['target_city'])&(att_metrics.scope=='Long journeys (total >=23 min)')]
for att_label in ATT_P['models']:
    att_group=att_long_table.loc[att_long_table.model==att_label].groupby('checkpoint_min')[['MAE_min','coverage_80']].mean()
    axes[0].plot(att_group.index,att_group.MAE_min,marker='o',color=ATT_COLOURS[att_label],label=att_label)
    axes[1].plot(att_group.index,att_group.coverage_80,marker='o',color=ATT_COLOURS[att_label])
axes[0].set(ylabel='Long-journey MAE (minutes)',title='The difficult tail: fixed journey membership')
axes[1].set(ylabel='80% interval coverage',title='Long-journey reliability')
axes[1].axhline(.8,ls='--',color='#28343b')
axes[1].set_ylim(0,1)
axes[1].yaxis.set_major_formatter(PercentFormatter(1))
for att_ax in axes:
    att_ax.set(xlabel='Elapsed journey time (minutes)',xticks=[3,5,8])
axes[0].legend(fontsize=9)
att_figure('29_attention_long_journey_audit')
att_interpret('Long means at least 23 minutes total recorded duration, equivalent to at least 20 minutes remaining at minute 3. Membership stays fixed as the journey unfolds. This evaluates the failure that motivated the architecture: lower aggregate error alone does not establish better long-trip predictions.')

fig,axes=plt.subplots(1,2,figsize=(13,5))
att_city_table=att_metrics.loc[(att_metrics.scope=='All paired journeys')&(att_metrics.checkpoint_min==8)]
att_cities=ATT_P['source_cities']+[ATT_P['target_city']]
for att_i,att_label in enumerate(ATT_P['models']):
    att_group=att_city_table.loc[att_city_table.model==att_label].groupby('city')[['MAE_min','coverage_80']].mean().reindex(att_cities)
    for att_ax,att_col in zip(axes,['MAE_min','coverage_80']):
        att_ax.bar(np.arange(4)+(att_i-1.5)*.18,att_group[att_col],width=.18,color=ATT_COLOURS[att_label],label=att_label)
for att_ax in axes:
    att_ax.set_xticks(np.arange(4),att_cities)
axes[0].set(ylabel='Mean absolute error (minutes)',title='Eight-minute checkpoint across cities')
axes[1].set(ylabel='80% interval coverage',title='Same source-only calibration rule')
axes[1].axhline(.8,ls='--',color='#28343b')
axes[1].set_ylim(0,1)
axes[1].yaxis.set_major_formatter(PercentFormatter(1))
axes[0].legend(fontsize=9)
att_figure('30_attention_city_comparison')
att_interpret('Source-city tests are within-city chronological tests; Xi’an is source-only transfer. Dates, sampling cadence, segment definitions and outcome mixtures differ. These bars do not isolate a causal city or fleet effect. Chengdu’s small paired cohort limits comparisons.')

# SECTION attention_explanations
# Choose a long Xi’an example by ID hash, without selecting on error or attention.
att_example_candidates=att_records.loc[att_records.attention_test & (att_records.city==ATT_P['target_city']) & (att_records.duration_min>=23)]
att_example_id=min(att_example_candidates.trip_id.unique(),key=att_hash)
att_example_rows=att_records.loc[(att_records.trip_id==att_example_id)&att_records.attention_test].sort_values('elapsed_min')
att_example_model=att_models[('Transformer + history attention',ATT_P['seeds'][0])]
att_example_trip=att_trip_tables[ATT_P['target_city']].set_index('trip_id').loc[att_example_id]
fig,axes=plt.subplots(1,3,figsize=(15,5))
att_example_weights=[]
for att_ax,(att_index,att_row) in zip(axes,att_example_rows.iterrows()):
    att_xy=np.column_stack([att_example_trip.x,att_example_trip.y])/1000
    att_past=np.asarray(att_example_trip.times)<=att_row.elapsed_min*60
    att_ax.plot(att_xy[att_past,0],att_xy[att_past,1],color='#2471a3',lw=2,label='Observed GPS only')
    att_ax.scatter(att_xy[0,0],att_xy[0,1],marker='s',c='#28343b',s=35,label='Recorded start')
    att_ax.scatter(att_xy[-1,0],att_xy[-1,1],marker='*',c='#bb7b19',s=110,label='Supplied endpoint')
    att_ax.scatter(att_row.current_lon*0+att_xy[att_past][-1,0],att_xy[att_past][-1,1],c='#8a4b95',s=40)
    att_ax.set_aspect('equal',adjustable='datalim')
    att_ax.set(xlabel='UTM zone 49N easting (km)',ylabel='Northing (km)',title=f'Observed through {int(att_row.elapsed_min)} minutes')
    with torch.no_grad():
        _,att_weights=att_example_model(*att_batch([att_index],'attention'),explain=True)
    att_w=att_weights.numpy()[0,0]
    for att_rank,(att_neighbor,att_weight_value) in enumerate(zip(att_neighbors[att_index],att_w),start=1):
        if att_neighbor>=0:
            att_neighbor_record=att_records.iloc[att_neighbor]
            att_example_weights.append({'checkpoint_min':att_row.elapsed_min,'rank':att_rank,'weight':float(att_weight_value),
                'history_city':att_neighbor_record.city,'history_trip_id':att_neighbor_record.trip_id,
                'history_remaining_min':att_neighbor_record.remaining_min,'history_completion_utc':att_neighbor_record.completion_utc})
axes[0].legend(fontsize=9,loc='best')
fig.suptitle('One hash-selected long Xi’an journey: true projected GPS, no inferred future street route')
att_figure('31_attention_observed_prefix_maps')
att_interpret('These panels reveal only the path observed at each prediction. The supplied endpoint is visible, but the future route is hidden. The example was fixed by journey ID hash among long journeys, not chosen for attractive predictions. No validated street graph or route posterior is implied.')

att_attention_table=pd.DataFrame(att_example_weights)
att_attention_table.to_csv(ATT_OUT/'example_history_attention.csv',index=False)
fig,axes=plt.subplots(1,3,figsize=(15,5))
for att_ax,att_minute in zip(axes,ATT_P['checkpoints_minutes']):
    att_group=att_attention_table.loc[att_attention_table.checkpoint_min==att_minute].sort_values('rank')
    att_labels=[f'{int(row.rank)} · {row.history_city}\n{row.history_remaining_min:.1f} min recorded' for row in att_group.itertuples()]
    att_ax.barh(att_labels,att_group.weight,color='#8a4b95')
    att_ax.invert_yaxis()
    att_ax.set(xlabel='Mean attention weight across four heads',title=f'Historical comparisons at {att_minute} min',xlim=(0,1))
att_figure('32_attention_historical_weights')
att_interpret('Each bar describes an earlier completed source trip retrieved using observable features. Its recorded remaining time is allowed as historical evidence. Attention weights show the model’s internal weighting; they are not calibrated probabilities of sharing a route and do not establish a causal explanation. The uniform-history control tests whether learned weighting helps beyond simply supplying historical outcomes.')

# SECTION attention_queries
att_countdown_rows=[]
att_sql_rows=[]
att_latency_rows=[]
for (att_label,att_seed),att_result in att_results.items():
    att_city_result=att_result.loc[att_result.city==ATT_P['target_city']]
    att_initial=att_city_result.loc[att_city_result.elapsed_min==3].set_index('trip_id')
    att_latest=att_city_result.loc[att_city_result.elapsed_min==8].set_index('trip_id').loc[att_initial.index]
    att_countdown=np.maximum(0,att_initial.eta_min.to_numpy()-5)
    att_countdown_rows.append({'model':att_label,'seed':att_seed,'journeys':len(att_latest),
        'clock_countdown_MAE_min':float(np.abs(att_countdown-att_latest.remaining_min).mean()),
        'fresh_GPS_MAE_min':float(np.abs(att_latest.eta_min-att_latest.remaining_min).mean())})
    # Query each saved model version at minute 8; event calibration remains separate
    # from the raw finite CDF. Compare direct atom arithmetic with an exact cache.
    att_stem=att_slug(att_label)+'_'+str(att_seed)
    att_atoms=np.load(ATT_OUT/'issued'/(att_stem+'_atoms.npz'))
    att_all_result=att_result.reset_index(drop=True)
    att_select=(att_all_result.city==ATT_P['target_city'])&(att_all_result.elapsed_min==8)
    att_values=att_atoms['times'][att_select.to_numpy()]
    att_current=att_all_result.loc[att_select].reset_index(drop=True)
    att_db=sqlite3.connect(':memory:')
    att_db.execute('CREATE TABLE atoms(trip_id TEXT, time_min REAL, mass REAL)')
    att_db.execute('CREATE TABLE cache(trip_id TEXT PRIMARY KEY, p_raw REAL)')
    att_db.executemany('INSERT INTO atoms VALUES (?,?,?)',
        [(identifier,float(value),float(mass)) for identifier,row in zip(att_current.trip_id,att_values) for value,mass in zip(row,ATT_MASS)])
    att_db.execute('CREATE INDEX atom_time ON atoms(time_min,trip_id)')
    att_db.executemany('INSERT INTO cache VALUES (?,?)',zip(att_current.trip_id,att_current.prob_raw))
    att_db.commit()
    att_direct='SELECT trip_id,SUM(CASE WHEN time_min<=5 THEN mass ELSE 0 END) FROM atoms GROUP BY trip_id'
    att_cached='SELECT trip_id,p_raw FROM cache'
    att_direct_values=dict(att_db.execute(att_direct).fetchall())
    att_cache_values=dict(att_db.execute(att_cached).fetchall())
    assert att_direct_values.keys()==att_cache_values.keys()
    att_max_error=max(abs(att_direct_values[key]-att_cache_values[key]) for key in att_direct_values)
    assert att_max_error<1e-12
    att_event=att_calibrations[(att_label,att_seed,8)][1]
    att_direct_probability=att_event.predict([att_direct_values[identifier] for identifier in att_current.trip_id])
    att_sql_rows.append({'model':att_label,'seed':att_seed,'journeys':len(att_current),
        'maximum_raw_probability_error':att_max_error,'selected':int((att_direct_probability>=.8-1e-12).sum()),
        'direct_cache_membership_equal':bool(np.array_equal(att_direct_probability>=.8-1e-12,att_current.prob.to_numpy()>=.8-1e-12))})
    for att_method,att_sql in [('Direct atom sum',att_direct),('Deadline cache',att_cached)]:
        for _ in range(3):
            att_db.execute(att_sql).fetchall()
        att_samples=[]
        for _ in range(15):
            att_tick=time.perf_counter()
            att_db.execute(att_sql).fetchall()
            att_samples.append((time.perf_counter()-att_tick)*1000)
        att_latency_rows.append({'model':att_label,'seed':att_seed,'method':att_method,
            'journeys':len(att_current),'p50_ms':float(np.median(att_samples)),
            'p95_ms':float(np.quantile(att_samples,.95))})
    att_db.close()
att_countdown_table=pd.DataFrame(att_countdown_rows)
att_countdown_table.to_csv(ATT_OUT/'countdown_control.csv',index=False)
pd.DataFrame(att_sql_rows).to_csv(ATT_OUT/'query_agreement.csv',index=False)
pd.DataFrame(att_latency_rows).to_csv(ATT_OUT/'query_latency.csv',index=False)
fig,axes=plt.subplots(1,2,figsize=(13,5))
att_control=att_countdown_table.groupby('model')[['clock_countdown_MAE_min','fresh_GPS_MAE_min']].mean().reindex(ATT_P['models'])
att_labels=['Trees','Prefix','Uniform\nhistory','History\nattention']
axes[0].bar(np.arange(4)-.17,att_control.clock_countdown_MAE_min,.34,color='#b6c9d5',label='Translate minute-3 forecast')
axes[0].bar(np.arange(4)+.17,att_control.fresh_GPS_MAE_min,.34,color='#2471a3',label='Fresh minute-8 forecast')
axes[0].set_xticks(np.arange(4),att_labels)
axes[0].set(ylabel='Remaining-time MAE (minutes)',title='New observations versus clock countdown')
axes[0].legend(fontsize=9)
att_cost_table=pd.DataFrame(att_inference_costs).groupby('model').forward_ms_per_state.mean().reindex(ATT_P['models'])
axes[1].bar(np.arange(4),att_cost_table,color=[ATT_COLOURS[label] for label in ATT_P['models']])
axes[1].set_xticks(np.arange(4),att_labels)
axes[1].set(ylabel='Forward pass milliseconds per state',title='CPU batch inference; retrieval excluded')
att_figure('33_attention_countdown_and_compute')
att_interpret('The left panel holds the same Xi’an journeys and minute-8 outcomes fixed, making the countdown a control for elapsed time. The right panel times batched calibration/test forward passes, not single-request service latency. Historical index construction and retrieval are reported separately; in-memory SQLite timings exclude forecasting and insertion.')
display(pd.DataFrame(att_latency_rows).groupby(['model','method'])[['p50_ms','p95_ms']].mean().round(3))

# SECTION attention_conclusion
att_used_neighbors=att_neighbors[att_used_idx]
att_neighbor_valid=att_used_neighbors>=0
att_flat_history=att_used_neighbors[att_neighbor_valid]
att_completion_ns=att_records.completion_utc.dt.as_unit('ns').astype('int64').to_numpy()
att_cutoff_ns=att_records.archive_cutoff_utc.dt.as_unit('ns').astype('int64').to_numpy()
att_trip_ids=att_records.trip_id.to_numpy()
att_checks={
    'source_only_fitting':ATT_P['target_city'] not in set(att_records.iloc[att_fit_idx].city),
    'source_only_calibration':ATT_P['target_city'] not in set(att_records.iloc[att_cal_idx].city),
    'normalization_fit_ids_match':set(joblib.load(ATT_OUT/'models/normalization.joblib')['fit_trip_ids'])==set(att_records.iloc[att_fit_idx].trip_id),
    'all_prefix_observations_past':bool((att_records.full_prefix_max_observation_s<=att_records.elapsed_min*60).all()),
    'all_prefix_ages_qualified':bool((att_records.full_prefix_max_age_s<=90).all()),
    'fit_calibration_test_journeys_disjoint':not(set(att_records.iloc[att_fit_idx].trip_id)&set(att_records.iloc[att_cal_idx].trip_id)) and not(set(att_records.iloc[att_fit_idx].trip_id)&set(att_records.iloc[att_test_idx].trip_id)),
    'atom_masses_nonnegative_and_normalized':bool((ATT_MASS>=0).all() and np.isclose(ATT_MASS.sum(),1)),
    'three_initializations_all_fixed_epochs':len(att_training_log)==3*3*ATT_P['epochs'],
    'same_evaluation_ids_for_all_models':all(set(zip(frame.trip_id,frame.elapsed_min))==set(zip(att_reference.trip_id,att_reference.elapsed_min)) for frame in att_results.values()),
    'historical_ids_are_source_fit_only':bool(np.isin(att_neighbors[att_used_idx][att_neighbors[att_used_idx]>=0],att_fit_idx).all()),
    'historical_labels_complete_before_query_day':bool((att_completion_ns[np.maximum(att_used_neighbors,0)]<att_cutoff_ns[att_used_idx,None])[att_neighbor_valid].all()),
    'historical_retrieval_keys_exclude_outcomes':'remaining_min' not in ATT_FEATURES and 'duration_min' not in ATT_FEATURES,
    'no_query_self_retrieval':bool((att_trip_ids[np.maximum(att_used_neighbors,0)]!=att_trip_ids[att_used_idx,None])[att_neighbor_valid].all()),
    'saved_forecasts_unchanged':all(att_digest(ATT_OUT/'issued'/name)==digest for name,digest in att_issued_hashes.items()),
    'saved_forecasts_exclude_outcomes':all(not({'remaining_min','duration_min','event_observed','CRPS_min'} & set(pd.read_parquet(ATT_OUT/'issued'/name).columns)) for name in att_issued_hashes),
    'direct_cache_probabilities_and_decisions_equal':all(row['maximum_raw_probability_error']<1e-12 and row['direct_cache_membership_equal'] for row in att_sql_rows),
    'original_source_freeze_preserved':all(att_digest(ATT_ROOT/name)==digest for name,digest in json.loads((ATT_ROOT/'outputs/fourth_city_source_freeze.json').read_text())['files'].items())}
assert all(att_checks.values()),att_checks
att_target_summary=att_target_table.groupby(['model','checkpoint_min'])[['MAE_min','CRPS_min','coverage_80','width_min','Brier']].mean()
att_long_summary=att_long_table.groupby(['model','checkpoint_min'])[['MAE_min','coverage_80']].mean()
att_table_text='| Model | Checkpoint | MAE (min) | CRPS (min) | 80% coverage | Width (min) | Event Brier |\n|---|---:|---:|---:|---:|---:|---:|\n'
for (att_label,att_minute),att_row in att_target_summary.iterrows():
    att_table_text+=f'| {att_label} | {att_minute} | {att_row.MAE_min:.2f} | {att_row.CRPS_min:.2f} | {att_row.coverage_80:.1%} | {att_row.width_min:.2f} | {att_row.Brier:.3f} |\n'
att_tree8=att_target_summary.loc[('Checkpoint trees',8)]
att_plain8=att_target_summary.loc[('Prefix transformer',8)]
att_uniform8=att_target_summary.loc[('Transformer + uniform history',8)]
att_attention8=att_target_summary.loc[('Transformer + history attention',8)]
att_long_tree8=att_long_summary.loc[('Checkpoint trees',8)]
att_long_attention8=att_long_summary.loc[('Transformer + history attention',8)]
att_direction='improves' if att_attention8.MAE_min<att_plain8.MAE_min else 'does not improve'
att_weight_direction='improves' if att_attention8.MAE_min<att_uniform8.MAE_min else 'does not improve'
att_report=f'''# Observed-prefix attention experiment: measured findings

## Question and evidence

Can a temporal transformer use all observed prefix tokens and earlier completed journeys to improve reliable arrival queries? This section implements supervised sequence encoding, a uniform-history control, and learned historical cross-attention. It does not implement CBAM, U-Net or RL. No qualified traffic raster or connected Xi’an road graph is currently available to justify those branches.

The source fitting budget is at most 6,000 hash-selected whole journeys per city, identical across models. Source-city and whole-journey weights prevent the largest source and repeated checkpoints from dominating the loss. Twelve fixed epochs and three seeds are used without test-based selection. All previously inspected test periods remain exploratory. The existing source checkpoint model was trained on more journeys, so this newly matched tree control is the primary comparator for architecture claims.

## Fourth-city results

Numbers average the three neural initializations; the tree control is deterministic. All models evaluate identical Xi’an journeys at each checkpoint.

{att_table_text}

At minute 8, historical attention {att_direction} MAE relative to the prefix transformer ({att_plain8.MAE_min:.2f} → {att_attention8.MAE_min:.2f} minutes) and {att_weight_direction} it relative to uniform historical fusion ({att_uniform8.MAE_min:.2f} → {att_attention8.MAE_min:.2f}). The matched tree control has MAE {att_tree8.MAE_min:.2f} minutes. These results do not establish that attention helps beyond supplying historical labels unless the uniform-history comparison also supports that conclusion.

For fixed long journeys, minute-8 MAE is {att_long_tree8.MAE_min:.2f} minutes for trees and {att_long_attention8.MAE_min:.2f} for historical attention; 80% interval coverage is {att_long_tree8.coverage_80:.1%} versus {att_long_attention8.coverage_80:.1%}. Aggregate improvements cannot substitute for this tail audit. Source-only calibration has no conditional or cross-city coverage guarantee.

## Probability and database interpretation

Thirteen sorted predicted quantiles become finite time atoms with fixed normalized masses. The exact atom CDF is separate from the source-calibrated deadline probability and the expanded interval; calibration does not transform the whole distribution. Quantile crossing before sorting is recorded. The query event remains arrival by start + 13 minutes at all checkpoints. Empty selections have undefined observed success, never a fabricated zero success rate.

Direct atom sums and cached probabilities agree within 1e-12 for every model/seed at the minute-8 Xi’an query. This establishes arithmetic/cache agreement, not predictive correctness. Forward-pass timings exclude historical retrieval; retrieval took {att_retrieval_seconds:.2f} seconds including daily index construction. SQLite timings are warm in-memory execute-plus-fetch measurements, excluding inference and insertion. They are not an end-to-end live service benchmark.

## What this proves and what remains open

The experiment is an executed feasibility and ablation study: observed-prefix tokens, known endpoint, weather and available historical outcomes can be fused into normalized remaining-time objects and queried reproducibly. Three seeds quantify initialization sensitivity, not independent datasets. Complete-day resampling quantifies descriptive paired error differences without retraining the models or establishing independence. Only one target city was evaluated; this is not leave-one-city-out replication.

Historical matching uses relative geometry and portable features. Source queries search earlier same-city fitting trips; Xi’an searches earlier source-city fitting trips. This domain change must be considered when interpreting transfer. The archive excludes same-day outcomes and never contains target labels. Historical attention weights are internal diagnostics, not probabilities of route identity or causal feature explanations. Full-prefix 60-second sampling can miss brief stops; duplicated backward observations have explicit age/time features. Selection still requires completed 6–60-minute trajectories and survival to minute 8, limiting deployment claims. Historical hourly weather is retrospective reanalysis, not demonstrated live input availability.

Publication requires a fresh prospective protocol, additional target periods/cities, verified road/traffic inputs, matched literature implementations, stronger sequence baselines, and budget-matched tuning chosen only with development data. If a spatial branch is pursued, first define the field it predicts and validate that field’s labels. If RL is pursued, define a refresh/computation action and compare with fixed schedules and simple thresholds; RLER-TTE [57] already studies RL-triggered en-route prediction. Attention construction follows [56]; proposed CBAM and U-Net branches are contextual references [58, 59], not executed methods.

## Reproduction and audit

`attention_protocol.json` fixes all settings. `helpers/attention_investigation.py` is embedded verbatim in notebook section 27. Outputs include cohort membership, retrieval audit, model parameters, normalization, training curves, outcome-free issued forecasts, atoms, separate scored results, per-seed metrics, paired day differences, costs and SQL agreement. All {len(att_checks)} declared timing, partition, probability and preservation checks pass.
'''
(ATT_ROOT/'reports/ATTENTION_FINDINGS.md').write_text(att_report,encoding='utf-8')
att_json(ATT_OUT/'run_metadata.json',{'completed_utc':datetime.now(timezone.utc).isoformat(),
    'seconds':time.perf_counter()-ATT_START,'checks':att_checks,'protocol':ATT_P,
    'input_sha256':att_input_hashes,'model_sha256':att_model_hashes,'issued_forecast_sha256':att_issued_hashes,
    'fitting_states':len(att_fit_idx),'calibration_states':len(att_cal_idx),'test_states':len(att_test_idx),
    'retrieval_seconds':att_retrieval_seconds,'example_trip_id':att_example_id,'torch_version':torch.__version__,
    'figure_groups':7,'evaluation_status':'exploratory'})
display(pd.DataFrame({'Check':list(att_checks),'Passed':list(att_checks.values())}))
display(Markdown(att_report))
