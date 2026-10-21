"""Readable four-city investigation. Each # SECTION is embedded verbatim in the notebook.

The old protocol/model remain immutable. New evaluation files live under outputs/final.
"""
# SECTION setup
from pathlib import Path
import sys, json, hashlib, time, sqlite3, collections, zipfile, tarfile
from datetime import datetime, timezone

# Resolve the project from either the notebook directory or this helper file.
ROOT = Path.cwd()
if not (ROOT / 'protocol.json').exists():
    ROOT = ROOT.parent if (ROOT.parent / 'protocol.json').exists() else Path(__file__).resolve().parents[1]
FOUNDATION = ROOT.parent / '_archive/earlier_projects/Taxi_Journey_POC'
for directory in [ROOT / '.vendor', FOUNDATION / '.vendor', ROOT / 'helpers']:
    sys.path.insert(0, str(directory))

import numpy as np
import pandas as pd
import h5py
import geopandas as gpd
import shapely
from pyproj import Transformer
from scipy.ndimage import gaussian_filter1d
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.isotonic import IsotonicRegression
from threadpoolctl import threadpool_limits
from IPython.display import display, Markdown
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.ticker import PercentFormatter
import joblib

P = json.loads((ROOT / 'protocol.json').read_text())
FEATURES = P['portable_features']
SOURCE_CITIES = P['development_cities']
TARGET = "Xi'an"
CITIES = SOURCE_CITIES + [TARGET]
FINAL = ROOT / 'outputs/final'
DATA = ROOT / 'data/final'
FIG = FINAL / 'figures'
for directory in [FINAL, DATA, FIG]: directory.mkdir(parents=True, exist_ok=True)
RUN_START = time.perf_counter()
REBUILD_SOURCE_DATA = True  # Full raw decoding is enabled for the canonical run; False reuses audited caches.
REBUILD_TARGET_DATA = True  # Re-read the complete numeric Xi’an HDF; False reuses the new qualified cache.
RETRAIN_SOURCE_MODELS = True # Reproduce source training; primary target uses the saved pre-target freeze.
SEED = P['seed']
CITY = {
    'Porto': {'timezone': 'Europe/Lisbon', 'crs': 32629, 'bbox': [-8.70,41.11,-8.53,41.24], 'weather_point': [-8.61,41.15]},
    'San Francisco': {'timezone':'America/Los_Angeles','crs':32610,'bbox':[-122.55,37.60,-122.30,37.85],'weather_point':[-122.42,37.77]},
    'Chengdu': {'timezone':'Asia/Shanghai','crs':32648,'bbox':[103.80,30.45,104.25,30.90],'weather_point':[104.06,30.67]},
    "Xi'an": {'timezone':'Asia/Shanghai','crs':32649,'bbox':[108.70,34.05,109.20,34.50],'weather_point':[108.94,34.26]}}
TRANSFORMERS = {city: Transformer.from_crs(4326, setting['crs'], always_xy=True) for city, setting in CITY.items()}
Q = np.asarray(P['quantile_levels'])
EDGES = np.arange(0,60.1,2)
MASS = np.diff(np.r_[0, (Q[:-1]+Q[1:])/2, 1])
COLOURS = {'Porto':'#2471a3','San Francisco':'#bb7b19','Chengdu':'#52794f',"Xi'an":'#8a4b95'}
plt.rcParams.update({'figure.dpi':110,'savefig.dpi':145,'font.size':11,'axes.spines.top':False,
    'axes.spines.right':False,'axes.grid':True,'grid.alpha':.15,'figure.constrained_layout.use':True})

def slug(city): return city.replace(' ','_').replace("'", '_')
def save_json(path, obj): path.write_text(json.dumps(obj, indent=2, default=str), encoding='utf-8')
def checksum(path):
    with path.open('rb') as stream: return hashlib.file_digest(stream, 'sha256').hexdigest()
def show_figure(name):
    plt.gcf().savefig(FIG / (name+'.png'), bbox_inches='tight')
    plt.show(); plt.close()
def interpretation(text): display(Markdown('**Interpretation.** '+text))

# Verify that the source model, protocol and original run record still match the pre-target freeze.
freeze = json.loads((ROOT / 'outputs/fourth_city_source_freeze.json').read_text())
assert all(checksum(ROOT / name) == digest for name, digest in freeze['files'].items())
display(pd.DataFrame({'Role':['Three development sources','Unseen-city evaluation','Prediction state','Recorded target'],
    'Definition':['Porto + San Francisco + Chengdu',TARGET,'GPS observations at or before 3 minutes + known endpoint','Minutes from prediction to recorded endpoint']}))

# SECTION cleaning
def stable_sample(identifier, modulus):
    """Deterministically sample whole journeys, independent of their outcomes."""
    return int.from_bytes(hashlib.blake2b(identifier.encode(), digest_size=8).digest(),'big') % modulus == 0

def qualify(city, identifier, taxi, timestamps, coordinates, audit, modulus=1):
    """Convert an observed trajectory into one eligible journey; log the first rejection.

    Complete paths are allowed ONLY here to define benchmark eligibility and labels.
    Predictor construction below reads past checkpoints and the supplied endpoint.
    """
    audit['source_journeys'] += 1
    if not stable_sample(identifier, modulus): audit['outside_hash_sample'] += 1; return None
    audit['sampled_journeys'] += 1
    timestamps = np.asarray(timestamps, dtype=np.int64)
    geo = np.asarray(coordinates, dtype=float)
    if geo.ndim != 2 or geo.shape[1] != 2 or len(timestamps) != len(geo) or len(geo)<5 or not np.isfinite(geo).all():
        audit['malformed'] += 1; return None
    duration = (timestamps[-1]-timestamps[0])/60
    if not 6 <= duration <= 60: audit['duration_outside_scope'] += 1; return None
    dt = np.diff(timestamps)
    if (dt<=0).any() or (dt>120).any(): audit['nonmonotone_or_gap_gt120s'] += 1; return None
    lo, la, hi, ha = CITY[city]['bbox']
    if not ((geo[:,0]>=lo)&(geo[:,0]<=hi)&(geo[:,1]>=la)&(geo[:,1]<=ha)).all():
        audit['outside_roi'] += 1; return None
    x, y = TRANSFORMERS[city].transform(geo[:,0], geo[:,1])
    steps = np.hypot(np.diff(x),np.diff(y))
    if (steps/dt*3.6>150).any(): audit['gps_jump_gt150kmh'] += 1; return None
    elapsed = timestamps-timestamps[0]
    checkpoints = np.arange(0,181,60)
    # Search backwards: no interpolation from a GPS point after a checkpoint.
    indices = np.searchsorted(elapsed,checkpoints,side='right')-1
    if len(np.unique(indices))<3 or (checkpoints-elapsed[indices]>90).any():
        audit['insufficient_prefix'] += 1; return None
    return {'city':city,'trip_id':city+':'+identifier,'taxi_id':str(taxi),'timestamp':int(timestamps[0]),
        'duration_min':duration,'distance_km':steps.sum()/1000,'gps_cadence_median_s':float(np.median(dt)),
        'lon':geo[:,0].tolist(),'lat':geo[:,1].tolist(),'times':elapsed.tolist(),'x':x.tolist(),'y':y.tolist()}

def chronological_split(city, rows, audit):
    """Split by complete local days, excluding journeys crossing a boundary."""
    audit['duplicate_episode_ids_removed'] = len(rows)-len({r['trip_id'] for r in rows})
    trips = pd.DataFrame(rows).drop_duplicates('trip_id').sort_values(['timestamp','trip_id']).reset_index(drop=True)
    trips['start_utc'] = pd.to_datetime(trips.timestamp, unit='s', utc=True)
    trips['start_local'] = trips.start_utc.dt.tz_convert(CITY[city]['timezone'])
    days = sorted(trips.start_local.dt.strftime('%Y-%m-%d').unique())
    if city=='Porto': boundaries=['2014-01-18','2014-01-24'] # Preserve the original Porto benchmark.
    else:
        if len(days)<8: raise ValueError('Too few complete dates to separate learning and evaluation')
        boundaries=[days[int(.6*len(days))], days[int(.8*len(days))]]
    a,b=[pd.Timestamp(day,tz=CITY[city]['timezone']) for day in boundaries]
    trips['split']=np.where(trips.start_local<a,'train',np.where(trips.start_local<b,'calibration','test'))
    ends=trips.start_local+pd.to_timedelta(trips.duration_min,unit='m')
    crossing=((trips.split=='train')&(ends>=a))|((trips.split=='calibration')&(ends>=b))
    audit['split_boundary_excluded']=int(crossing.sum())
    trips=trips.loc[~crossing].reset_index(drop=True)
    metadata={'retained':len(trips),'splits':trips.split.value_counts().to_dict(),
        'earliest_local':str(trips.start_local.min()),'latest_local':str(trips.start_local.max()),
        'observed_days':len(days),'train_end_local':str(a),'calibration_end_local':str(b)}
    for key,value in metadata.items(): audit[key]=value
    return trips,dict(audit)

# SECTION source_adapters
def read_porto():
    """Decode real 15-second taxi polylines; read the large ZIP in bounded chunks."""
    audit=collections.Counter(); rows=[]
    archive=FOUNDATION/'data/raw/train.csv.zip'
    with zipfile.ZipFile(archive) as z, z.open('train.csv') as stream:
        for chunk in pd.read_csv(stream,chunksize=60000,dtype={'TRIP_ID':'str'}):
            audit['archive_rows']+=len(chunk)
            month=chunk.loc[chunk.TIMESTAMP.between(1388534400,1391212799)]
            audit['period_rows']+=len(month)
            for row in month.itertuples(index=False):
                if row.MISSING_DATA: audit['flagged_missing']+=1; continue
                try: geo=np.asarray(json.loads(row.POLYLINE),dtype=float)
                except (ValueError,TypeError): audit['malformed']+=1; continue
                timestamps=int(row.TIMESTAMP)+np.arange(len(geo))*15
                cleaned=qualify('Porto',row.TRIP_ID,row.TAXI_ID,timestamps,geo,audit,modulus=3)
                if cleaned: rows.append(cleaned)
    return chronological_split('Porto',rows,audit)

def occupied_episodes(timestamps, geo, occupancy, taxi, city, audit, modulus=1):
    """Accept occupied runs bracketed by observed empty states, without invented pickup times."""
    starts=np.flatnonzero(occupancy & ~np.r_[False,occupancy[:-1]])
    ends=np.flatnonzero(occupancy & ~np.r_[occupancy[1:],False])
    rows=[]
    for start,end in zip(starts,ends):
        if start==0 or end==len(timestamps)-1: audit['censored_occupancy_runs']+=1; continue
        if timestamps[start]-timestamps[start-1]>120 or timestamps[end+1]-timestamps[end]>120:
            audit['uncertain_transition_gt120s']+=1; continue
        identifier=str(taxi)+':'+str(int(timestamps[start]))
        if city=='Chengdu':
            # Published starts have minute resolution; reject states whose weather hour is ambiguous.
            second=int(timestamps[start]+180)%3600
            if second<60 or second>=3540: audit['ambiguous_weather_hour_from_minute_clock']+=1; continue
        cleaned=qualify(city,identifier,taxi,timestamps[start:end+1],geo[start:end+1],audit,modulus)
        if cleaned: rows.append(cleaned)
    return rows

def read_san_francisco():
    audit=collections.Counter(); rows=[]
    with tarfile.open(ROOT/'data/raw/cabspottingdata.tar.gz','r:gz') as archive:
        for member in archive.getmembers():
            if not member.isfile() or not Path(member.name).name.startswith('new_') or not member.name.endswith('.txt'): continue
            a=np.loadtxt(archive.extractfile(member))
            if a.ndim!=2 or a.shape[1]!=4: raise ValueError('Unexpected Cabspotting schema')
            a=a[np.argsort(a[:,3],kind='stable')]
            _,indices=np.unique(a[:,3],return_index=True)
            audit['duplicate_timestamps_removed']+=len(a)-len(indices)
            a=a[np.sort(indices)]
            rows+=occupied_episodes(a[:,3],a[:,[1,0]],a[:,2]==1,Path(member.name).stem,'San Francisco',audit,modulus=3)
    return chronological_split('San Francisco',rows,audit)

def read_chengdu():
    audit=collections.Counter(); rows=[]
    for part in ['train_00','train_01','train_02','train_03','train_04','test']:
        for line in (ROOT/'data/raw'/('DeepTTE_'+part+'.jsonl')).open():
            r=json.loads(line);audit['release_path_windows']+=1
            clock=pd.Timestamp(year=2014,month=8,day=int(r['dateID']),tz='Asia/Shanghai')+pd.Timedelta(minutes=int(r['timeID']))
            if clock.weekday()!=r['weekID']: raise ValueError('Source weekday contradicts reconstructed calendar')
            gap=np.asarray(r['time_gap'],dtype=float)
            if gap[0]!=0 or abs(gap[-1]-float(r['time']))>1: audit['inconsistent_elapsed_time']+=1; continue
            # Author values are seconds, despite the README's conflicting minute label.
            timestamps=int(clock.timestamp())+np.rint(gap).astype(np.int64)
            rows+=occupied_episodes(timestamps,np.column_stack([r['lngs'],r['lats']]),np.asarray(r['states'])==1,
                r['driverID'],'Chengdu',audit)
    return chronological_split('Chengdu',rows,audit)

# SECTION xian_adapter
def numeric_hdf_table(handle, group):
    """Read labelled numeric arrays only; never deserialize the provider's object/pickle blocks."""
    output={}
    g=handle[group]
    for key in g.keys():
        if not key.endswith('_items'): continue
        names=[v.decode('utf-8') for v in g[key][:]]
        values=g[key.replace('_items','_values')]
        if values.dtype.kind not in 'ifu': continue
        array=values[:]
        for index,name in enumerate(names): output[name]=array[:,index]
    return pd.DataFrame(output)

def read_xian():
    """Use all trajectories in the accessible UniTE release, not its small sample."""
    audit=collections.Counter(); rows=[]
    path=ROOT/'data/raw/Xi_an_full_unite.h5'
    assert checksum(path)=='9ec29c1adde8659a9610042afb5ea88b4d086ca32dfbd0c785794ac0da9a876a'
    with h5py.File(path,'r') as h:
        gps=numeric_hdf_table(h,'trips')
        info=numeric_hdf_table(h,'trip_info')
        road_centres=numeric_hdf_table(h,'road_info')
    # Pandas datetime64 nanoseconds are encoded in the numeric time block.
    # Primary interpretation matches the authors' Timestamp.timestamp() convention (UTC).
    gps['timestamp']=gps['time']//1_000_000_000
    audit['gps_rows']=len(gps);audit['released_trajectories']=len(info)
    audit['nanosecond_remainders']=int((gps['time']%1_000_000_000!=0).sum())
    gps=gps.sort_values(['trip','timestamp','seq_i'],kind='stable')
    duplicates=gps.duplicated(['trip','timestamp'])
    audit['duplicate_timestamps_removed']=int(duplicates.sum())
    gps=gps.loc[~duplicates]
    drivers=info.set_index('trip').driver
    for identifier,g in gps.groupby('trip',sort=False):
        cleaned=qualify(TARGET,str(identifier),drivers.get(identifier,'unknown'),g.timestamp.to_numpy(),g[['lng','lat']].to_numpy(),audit)
        if cleaned: rows.append(cleaned)
    road_centres.to_parquet(DATA/'Xi_an_road_centres.parquet',index=False)
    # Source length, road_prop and full-trip road IDs never enter the predictive feature table.
    return chronological_split(TARGET,rows,audit)

trips={};audits={}
loaders={'Porto':read_porto,'San Francisco':read_san_francisco,'Chengdu':read_chengdu,TARGET:read_xian}
for city in CITIES:
    if city in SOURCE_CITIES and not REBUILD_SOURCE_DATA:
        trips[city]=pd.read_parquet(ROOT/'data/processed'/(slug(city)+'_trips.parquet'))
        audits[city]=json.loads((ROOT/'data/processed'/(slug(city)+'_audit.json')).read_text())
    elif city==TARGET and not REBUILD_TARGET_DATA and (DATA/'Xi_an_trips.parquet').exists():
        trips[city]=pd.read_parquet(DATA/'Xi_an_trips.parquet')
        audits[city]=json.loads((DATA/'Xi_an_audit.json').read_text())
    else:
        trips[city],audits[city]=loaders[city]()
        trips[city].to_parquet(DATA/(slug(city)+'_trips.parquet'),index=False)
        save_json(DATA/(slug(city)+'_audit.json'),audits[city])
    print(city, len(trips[city]), 'qualified trajectories; splits',trips[city].split.value_counts().to_dict(),flush=True)

# SECTION feature_engineering
def get_weather(city, journeys):
    """Retrieve or reuse ERA5 hourly reanalysis at one representative city point."""
    raw=ROOT/'data/raw'/(slug(city)+'_weather.json')
    if not raw.exists():
        from urllib.parse import urlencode
        from acquire import download
        from prepare_cities import update_manifest
        lon,lat=CITY[city]['weather_point']
        query={'latitude':lat,'longitude':lon,'start_date':(journeys.start_utc.min()-pd.Timedelta(days=1)).strftime('%Y-%m-%d'),
            'end_date':(journeys.start_utc.max()+pd.Timedelta(days=1)).strftime('%Y-%m-%d'),
            'hourly':'temperature_2m,precipitation,wind_speed_10m','models':'era5','timezone':'UTC'}
        update_manifest(download(raw.name,'https://archive-api.open-meteo.com/v1/archive?'+urlencode(query),
            'https://open-meteo.com/en/docs/historical-weather-api'))
    weather=pd.DataFrame(json.loads(raw.read_text())['hourly'])
    weather['hour_utc']=pd.to_datetime(weather.pop('time'),utc=True)
    assert not weather.hour_utc.duplicated().any()
    return weather

def build_features(city, journeys, weather):
    """Same physical units and past-only feature definitions for every city."""
    rows=[]; checkpoints=np.arange(0,181,60)
    for r in journeys.itertuples():
        xy=np.column_stack([r.x,r.y]);elapsed=np.asarray(r.times)
        indices=np.searchsorted(elapsed,checkpoints,side='right')-1
        observed=xy[indices];observed_time=elapsed[indices]
        dt=np.diff(observed_time);steps=np.linalg.norm(np.diff(observed,axis=0),axis=1)
        speed=np.divide(steps*3.6,dt,out=np.zeros(3),where=dt>0)
        direction=observed[-1]-observed[-2]
        goal=xy[-1]-observed[-1] # Endpoint is assumed supplied at prediction, not inferred from the future.
        heading=np.dot(direction,goal)/max(np.linalg.norm(direction)*np.linalg.norm(goal),1)
        clock=r.start_local+pd.Timedelta(minutes=3)
        rows.append({'city':city,'trip_id':r.trip_id,'taxi_id':r.taxi_id,'split':r.split,'day':clock.strftime('%Y-%m-%d'),
            'prediction_utc':r.start_utc+pd.Timedelta(minutes=3),'remaining_min':r.duration_min-3,'duration_min':r.duration_min,
            'gps_cadence_median_s':r.gps_cadence_median_s,'distance_km':r.distance_km,
            'remaining_straight_km':np.linalg.norm(goal)/1000,'origin_goal_km':np.linalg.norm(xy[-1]-xy[0])/1000,
            'progress_km':(np.linalg.norm(xy[-1]-xy[0])-np.linalg.norm(goal))/1000,
            'prefix_speed_kmh':steps.sum()/1000/(3/60),'speed_last_kmh':speed[-1],
            'speed_variation_kmh':np.std(speed),'stop_fraction':float(np.mean(speed<2)),
            'heading_to_goal':heading,'observation_age_s':180-observed_time[-1],
            'hour_sin':np.sin(2*np.pi*(clock.hour+clock.minute/60)/24),'hour_cos':np.cos(2*np.pi*(clock.hour+clock.minute/60)/24),
            'weekday_sin':np.sin(2*np.pi*clock.weekday()/7),'weekday_cos':np.cos(2*np.pi*clock.weekday()/7),
            'current_x':observed[-1,0],'current_y':observed[-1,1],
            'current_lon':r.lon[indices[-1]],'current_lat':r.lat[indices[-1]],'goal_lon':r.lon[-1],'goal_lat':r.lat[-1],
            'max_prefix_time_s':int(observed_time.max())})
    features=pd.DataFrame(rows)
    features['hour_utc']=features.prediction_utc.dt.floor('h')
    features=features.merge(weather,on='hour_utc',how='left',validate='many_to_one')
    assert features[FEATURES].notna().all().all(), 'Missing weather or a predictive feature'
    assert (features.max_prefix_time_s<=180).all(), 'Future observation leakage'
    assert not features.trip_id.duplicated().any()
    return features

data={}; weather={}; parity={}
for city in CITIES:
    weather[city]=get_weather(city,trips[city])
    data[city]=build_features(city,trips[city],weather[city])
    if city in SOURCE_CITIES:
        original=pd.read_parquet(ROOT/'data/processed'/(slug(city)+'_features.parquet')).set_index('trip_id')
        rebuilt=data[city].set_index('trip_id').loc[original.index]
        parity[city]=float(np.abs(rebuilt[FEATURES].to_numpy()-original[FEATURES].to_numpy()).max())
        assert set(rebuilt.index)==set(original.index) and parity[city]<1e-9
    data[city].to_parquet(DATA/(slug(city)+'_features.parquet'),index=False)
save_json(FINAL/'preparation_audit.json',{'city_audits':audits,'source_feature_max_difference':parity})
display(pd.DataFrame([{'city':c,'first_local':str(trips[c].start_local.min()),'last_local':str(trips[c].start_local.max()),
    'qualified':len(trips[c]),'train':int((trips[c].split=='train').sum()),'calibration':int((trips[c].split=='calibration').sum()),
    'test':int((trips[c].split=='test').sum()),'median_cadence_seconds':trips[c].gps_cadence_median_s.median()} for c in CITIES]))
display(pd.DataFrame([{'city':c,'prediction_utc':str(data[c].prediction_utc.iloc[0]),'weather_hour_utc':str(data[c].hour_utc.iloc[0]),
    'temperature_C':data[c].temperature_2m.iloc[0],'rain_mm':data[c].precipitation.iloc[0]} for c in CITIES]))
example=trips[TARGET].iloc[0]
display(pd.DataFrame({'elapsed_s':example.times[:8],'longitude':example.lon[:8],'latitude':example.lat[:8]}))
display(data[TARGET].loc[data[TARGET].trip_id==example.trip_id,FEATURES+['remaining_min']].T.rename(columns={0:'One processed Xi’an journey'}))

# SECTION road_context
def read_street_context(city):
    """Decode real street geometries and project to metres; use only as map context."""
    if city=='Porto':
        archive=FOUNDATION/'data/raw/portugal_roads_2014-01-01.zip'
        g=gpd.read_file('zip://'+archive.as_posix(),layer='gis_osm_roads_free_1',bbox=tuple(CITY[city]['bbox']))
        allowed=['motorway','motorway_link','trunk','trunk_link','primary','primary_link','secondary','secondary_link',
            'tertiary','tertiary_link','residential','unclassified','living_street','service']
        g=g.loc[g.fclass.isin(allowed)]
    elif city=='San Francisco':
        frames=[]
        for county in ['06075','06081']:
            g=gpd.read_file('zip://'+(ROOT/'data/raw'/('tl_2008_'+county+'_edges.zip')).as_posix())
            frames.append(g.loc[g.MTFCC.isin(['S1100','S1200','S1400','S1630','S1640'])][['geometry']])
        g=pd.concat(frames,ignore_index=True)
    elif city=='Chengdu':
        records=pd.read_csv(ROOT/'data/raw/HTP/chengdu/rn/edge_info.csv')
        g=gpd.GeoDataFrame(geometry=shapely.from_wkt(records.geometry),crs=4326)
    else: raise ValueError('Xi’an provides road centres, not full edge geometry; do not fabricate streets.')
    return g[['geometry']].to_crs(CITY[city]['crs']).reset_index(drop=True)

road_context={city:read_street_context(city) for city in SOURCE_CITIES}
display(pd.DataFrame([{'city':c,'street_geometries':len(g),'projected_CRS':str(g.crs),
    'predictor_status':'Map context only; no shared road features'} for c,g in road_context.items()]))

# SECTION distribution_model
def duration_weights(train):
    """Smooth two-minute label frequencies, then softly upweight rare duration bins."""
    counts,_=np.histogram(train.remaining_min,bins=EDGES)
    smooth=gaussian_filter1d(counts.astype(float),P['duration_weight_smoothing_bins'])
    reference=np.median(smooth[smooth>0])
    curve=np.clip((reference/np.maximum(smooth,1))**P['duration_weight_exponent'],*P['duration_weight_clip'])
    return curve,counts,smooth

def weight_for(values,curve):
    return curve[np.clip(np.searchsorted(EDGES,values,side='right')-1,0,len(curve)-1)]

def weighted_quantile(values,masses,quantile):
    indices=np.argmax(np.cumsum(masses,axis=1)>=quantile,axis=1)
    return values[np.arange(len(values)),indices]

def forecast(records,values,masses):
    """Evaluate a finite predictive distribution against recorded outcomes."""
    masses=masses/masses.sum(axis=1,keepdims=True)
    columns=['city','trip_id','taxi_id','day','split','remaining_min','duration_min',
        'remaining_straight_km','precipitation','gps_cadence_median_s']
    f=records[columns].reset_index(drop=True).copy()
    for name,q in [('eta_min',.5),('low_raw',.1),('high_raw',.9)]:
        f[name]=weighted_quantile(values,masses,q)
    y=f.remaining_min.to_numpy()
    f['prob_raw']=(masses*(values<=10)).sum(axis=1)
    # CRPS scores the whole finite distribution, rather than only its median.
    f['crps_min']=(masses*np.abs(values-y[:,None])).sum(axis=1)-.5*(
        masses[:,:,None]*masses[:,None,:]*np.abs(values[:,:,None]-values[:,None,:])).sum(axis=(1,2))
    f['raw_crossing_rate']=0.
    return f

class DistributionModel:
    """One fixed quantile regressor per level; no city-specific coordinates or IDs."""
    def fit(self,train,balanced=False):
        self.columns=list(FEATURES)
        self.curve,self.hist,self.smooth=duration_weights(train)
        self.balanced=balanced
        city_counts=train.city.value_counts()
        # In pooled training each source city has the same total loss contribution.
        city_weight=train.city.map(lambda c:len(train)/(len(city_counts)*city_counts[c])).to_numpy()
        weights=city_weight*(weight_for(train.remaining_min.to_numpy(),self.curve) if balanced else 1)
        weights=weights/weights.mean()
        self.models=[]
        with threadpool_limits(limits=1):
            for q in Q:
                model=HistGradientBoostingRegressor(loss='quantile',quantile=float(q),
                    max_iter=P['boosting_iterations'],max_leaf_nodes=P['maximum_leaf_nodes'],
                    min_samples_leaf=P['minimum_samples_leaf'],learning_rate=.08,
                    l2_regularization=1,early_stopping=False,random_state=SEED)
                model.fit(train[self.columns],train.remaining_min,sample_weight=weights)
                self.models.append(model)
        return self

    def predict(self,records,correct=False):
        with threadpool_limits(limits=1):
            raw=np.column_stack([model.predict(records[self.columns]) for model in self.models])
        crossing=float(np.mean(np.any(np.diff(raw,axis=1)<0,axis=1)))
        # Rearrangement is required because independent quantile regressors can cross.
        values=np.sort(np.clip(raw,0,57),axis=1)
        masses=np.broadcast_to(MASS,values.shape).copy()
        if correct:
            # Approximate the inverse of the deliberate duration reweighting.
            # This is a diagnostic approximation, not an exact posterior correction.
            masses/=weight_for(values,self.curve)
        masses/=masses.sum(axis=1,keepdims=True)
        f=forecast(records,values,masses);f['raw_crossing_rate']=crossing
        return f,values,masses

# SECTION calibration_metrics
def calibrator(calibration):
    """Fit interval expansion and ten-minute event calibration on earlier held-out data."""
    scores=np.maximum.reduce([calibration.low_raw.to_numpy()-calibration.remaining_min.to_numpy(),
        calibration.remaining_min.to_numpy()-calibration.high_raw.to_numpy(),np.zeros(len(calibration))])
    level=min(1,np.ceil((len(calibration)+1)*.8)/len(calibration))
    correction=float(np.quantile(scores,level,method='higher'))
    isotonic=IsotonicRegression(out_of_bounds='clip').fit(calibration.prob_raw,(calibration.remaining_min<=10).astype(int))
    return correction,isotonic

def apply_calibration(f,correction,isotonic):
    f=f.copy()
    f['low']=np.maximum(0,f.low_raw-correction)
    f['high']=np.minimum(57,f.high_raw+correction)
    f['prob']=isotonic.predict(f.prob_raw) # Valid only for the predeclared ten-minute event.
    f['signed_error_min']=f.eta_min-f.remaining_min
    f['abs_error_min']=np.abs(f.signed_error_min)
    f['covered']=f.remaining_min.between(f.low,f.high)
    f['interval_width_min']=f.high-f.low
    f['deadline_observed']=(f.remaining_min<=10).astype(int)
    f['brier']=(f.prob-f.deadline_observed)**2
    f['duration_bin']=pd.cut(f.remaining_min,[3,10,20,57.001],right=False,labels=['3–<10 min','10–<20 min','20–57 min'])
    return f

def metrics(f):
    return {'test_trips':len(f),'MAE_min':float(f.abs_error_min.mean()),
        'RMSE_min':float(np.sqrt(np.mean(f.signed_error_min**2))),'bias_min':float(f.signed_error_min.mean()),
        'CRPS_min':float(f.crps_min.mean()),'coverage_80':float(f.covered.mean()),
        'width_min':float(f.interval_width_min.mean()),'Brier':float(f.brier.mean()),
        'macro_duration_MAE_min':float(f.groupby('duration_bin',observed=True).abs_error_min.mean().mean()),
        'raw_crossing_rate':float(f.raw_crossing_rate.iloc[0])}

def paired_day_bootstrap(reference,candidate,repetitions=2000):
    """Resample whole days to retain within-day dependence; negative delta favours candidate."""
    joined=reference[['trip_id','day','abs_error_min']].merge(candidate[['trip_id','abs_error_min']],
        on='trip_id',validate='one_to_one',suffixes=('_reference','_candidate'))
    joined['delta']=joined.abs_error_min_candidate-joined.abs_error_min_reference
    day=joined.groupby('day').delta.agg(['sum','count'])
    rng=np.random.default_rng(SEED)
    indices=rng.integers(0,len(day),size=(repetitions,len(day)))
    samples=day['sum'].to_numpy()[indices].sum(axis=1)/day['count'].to_numpy()[indices].sum(axis=1)
    return {'delta_MAE_min':float(joined.delta.mean()),'day_bootstrap_95':np.quantile(samples,[.025,.975]).tolist(),
        'test_days':len(day),'caution':'Few days and selected releases limit population-level inference.'}

# SECTION source_experiments
local_predictions={};local_models={};source_rows=[];training_seconds={}
for city in SOURCE_CITIES:
    d=data[city];train=d.loc[d.split=='train'];cal=d.loc[d.split=='calibration'];test=d.loc[d.split=='test']
    started=time.perf_counter()
    if RETRAIN_SOURCE_MODELS:
        natural=DistributionModel().fit(train)
        balanced=DistributionModel().fit(train,balanced=True)
        for name,model,correct in [('natural',natural,False),('balanced',balanced,False),('corrected',balanced,True)]:
            cp,_,_=model.predict(cal,correct);tp,v,w=model.predict(test,correct)
            correction,isotonic=calibrator(cp)
            result=apply_calibration(tp,correction,isotonic)
            local_predictions[(city,name)]=result
            local_models[(city,name)]=(model,correction,isotonic,correct)
            result.to_parquet(FINAL/(slug(city)+'_'+name+'_predictions.parquet'),index=False)
            source_rows.append({'city':city,'model':name,**metrics(result)})
    else:
        for name in ['natural','balanced','corrected']:
            result=pd.read_parquet(ROOT/'outputs'/(slug(city)+'_'+name+'_predictions.parquet'))
            local_predictions[(city,name)]=result
            source_rows.append({'city':city,'model':name,**metrics(result)})
    training_seconds[city]=time.perf_counter()-started
    print(city,'source experiment completed in',round(training_seconds[city],1),'seconds',flush=True)
source_metrics=pd.DataFrame(source_rows)
source_metrics.to_csv(FINAL/'source_city_metrics.csv',index=False)
display(source_metrics.round(4))

all_source=pd.concat([data[c] for c in SOURCE_CITIES],ignore_index=True)
source_train=all_source.loc[all_source.split=='train']
source_cal=all_source.loc[all_source.split=='calibration']
source_test=all_source.loc[all_source.split=='test']

# SECTION frozen_evaluation
# This is our own locally generated model bundle, never a downloaded provider model.
import experiment  # Defines the class stored in the original frozen joblib artifact.
frozen=joblib.load(ROOT/'outputs/models/pooled_source_model.joblib')
assert frozen['protocol_sha256']==checksum(ROOT/'protocol.json')
target_test=data[TARGET].loc[data[TARGET].split=='test'].copy()
started=time.perf_counter()
raw,values,masses=frozen['model'].predict(target_test)
primary=apply_calibration(raw,frozen['correction'],frozen['isotonic'])
inference_seconds=time.perf_counter()-started
primary.to_parquet(FINAL/'Xi_an_frozen_transfer_predictions.parquet',index=False)
np.savez_compressed(FINAL/'Xi_an_frozen_transfer_atoms.npz',times=values,probabilities=masses)
first_evaluation={'evaluated_utc':datetime.now(timezone.utc).isoformat(),
    'source_freeze':freeze,'source_model_sha256':checksum(ROOT/'outputs/models/pooled_source_model.joblib'),
    'target_file_sha256':checksum(ROOT/'data/raw/Xi_an_full_unite.h5'),'metrics':metrics(primary),
    'target_learning_used':False,'inference_seconds':inference_seconds}
if not (FINAL/'first_target_evaluation.json').exists():
    save_json(FINAL/'first_target_evaluation.json',first_evaluation)
else:
    original_evaluation=json.loads((FINAL/'first_target_evaluation.json').read_text())
    assert np.isclose(original_evaluation['metrics']['MAE_min'],metrics(primary)['MAE_min'])
print('Frozen source-only Xi’an evaluation recorded:',metrics(primary),flush=True)

# Reproduce pooled training from source records only; compare with the frozen artifact.
if RETRAIN_SOURCE_MODELS:
    pooled=DistributionModel().fit(source_train)
    probe=target_test.head(200)
    _,fresh_v,_=pooled.predict(probe)
    _,frozen_v,_=frozen['model'].predict(probe)
    assert np.allclose(fresh_v,frozen_v,atol=1e-9), 'Reproduced model differs from pre-target freeze'

# SECTION target_references
# Source-only unconditional prior: this benchmark learns no relationship with trip features.
city_counts=source_train.city.value_counts()
weights=source_train.city.map(lambda c:1/city_counts[c]).to_numpy()
order=np.argsort(source_train.remaining_min.to_numpy(),kind='stable')
ordered_y=source_train.remaining_min.to_numpy()[order]
cumulative=np.cumsum(weights[order]);cumulative/=cumulative[-1]
prior_atoms=np.interp(Q,cumulative,ordered_y)
def prior_forecast(records):
    return forecast(records,np.tile(prior_atoms,(len(records),1)),np.tile(MASS,(len(records),1)))
prior_correction,prior_isotonic=calibrator(prior_forecast(source_cal))
prior=apply_calibration(prior_forecast(target_test),prior_correction,prior_isotonic)

# Local reference is permitted only AFTER recording the frozen zero-shot evaluation.
# Its earlier Xi’an labels make it an in-city comparison, not an unseen-city model.
target_train=data[TARGET].loc[data[TARGET].split=='train']
target_cal=data[TARGET].loc[data[TARGET].split=='calibration']
local_target_model=DistributionModel().fit(target_train)
cp,_,_=local_target_model.predict(target_cal)
local_correction,local_isotonic=calibrator(cp)
tp,_,_=local_target_model.predict(target_test)
local=apply_calibration(tp,local_correction,local_isotonic)
target_predictions={'Source-only prior':prior,'Frozen three-city transfer':primary,'Xi’an local reference':local}
target_metrics=pd.DataFrame([{'model':name,**metrics(f)} for name,f in target_predictions.items()])
target_metrics.to_csv(FINAL/'fourth_city_metrics.csv',index=False)
for name,f in target_predictions.items(): f.to_parquet(FINAL/('Xi_an_'+slug(name)+'_predictions.parquet'),index=False)
effects={name:paired_day_bootstrap(prior,f) for name,f in target_predictions.items() if name!='Source-only prior'}
effects['local_minus_transfer']=paired_day_bootstrap(primary,local)
save_json(FINAL/'fourth_city_effects.json',effects)
band_rows=[]
for name,f in target_predictions.items():
    for band,g in f.groupby('duration_bin',observed=True): band_rows.append({'model':name,'duration_bin':str(band),**metrics(g)})
target_bands=pd.DataFrame(band_rows)
target_bands.to_csv(FINAL/'fourth_city_duration_metrics.csv',index=False)
display(target_metrics.round(4));display(pd.DataFrame(effects).T)

# Sensitivity uses the SAME frozen model. No alternate assumption is chosen using these scores.
shifted=target_test.copy()
shifted_clock=shifted.prediction_utc-pd.Timedelta(hours=8)
shifted_local=shifted_clock.dt.tz_convert('Asia/Shanghai')
shifted['hour_sin']=np.sin(2*np.pi*(shifted_local.dt.hour+shifted_local.dt.minute/60)/24)
shifted['hour_cos']=np.cos(2*np.pi*(shifted_local.dt.hour+shifted_local.dt.minute/60)/24)
shifted['weekday_sin']=np.sin(2*np.pi*shifted_local.dt.weekday/7)
shifted['weekday_cos']=np.cos(2*np.pi*shifted_local.dt.weekday/7)
alternate_weather=weather[TARGET].set_index('hour_utc').loc[shifted_clock.dt.floor('h')]
shifted[FEATURES[-3:]]=alternate_weather[FEATURES[-3:]].to_numpy()
sp,_,_=frozen['model'].predict(shifted)
alternate=apply_calibration(sp,frozen['correction'],frozen['isotonic'])
clock_sensitivity=pd.DataFrame([{'assumption':'Author timestamp convention: UTC',**metrics(primary)},
    {'assumption':'Alternative: encoded wall clock was local (−8 h)',**metrics(alternate)}])
clock_sensitivity.to_csv(FINAL/'Xi_an_clock_sensitivity.csv',index=False)
display(clock_sensitivity.round(4))

# SECTION data_visuals
# A single flow diagram fixes the observation/prediction/evaluation boundary.
fig,ax=plt.subplots(figsize=(12,3.3));ax.axis('off')
stages=['Raw GPS + calendar\n+ same-date weather','Clean whole journeys\n+ chronological split','Past 3 min + goal\n→ portable features','Source-only distribution\n→ arrival probability','Later recorded arrival\n→ error + reliability']
for i,label in enumerate(stages):
    x=.02+i*.20
    ax.text(x,.62,label,transform=ax.transAxes,ha='left',va='center',fontsize=10,
        bbox={'boxstyle':'round,pad=.6','facecolor':'#edf3f7','edgecolor':'#a7b8c5'})
    if i<4:ax.annotate('',xy=(x+.195,.62),xytext=(x+.17,.62),xycoords='axes fraction',arrowprops={'arrowstyle':'->'})
ax.text(.5,.14,'Porto, San Francisco and Chengdu learn the rule. Xi’an tests transfer. SQL retrieves forecasts satisfying a probability threshold.',
    transform=ax.transAxes,ha='center',fontsize=10)
ax.set_title('One end-to-end arrival-probability investigation')
show_figure('01_project_flow')
interpretation('The recorded future is evaluation evidence. Only the first three minutes, assumed known goal, local clock and historical weather enter the portable model. Street context maps orient the reader; the current transfer model does not infer a future route.')

fig,axes=plt.subplots(4,1,figsize=(12,9))
for ax,city in zip(axes,CITIES):
    grouped=data[city].groupby(['day','split']).size().unstack(fill_value=0)
    bottom=np.zeros(len(grouped))
    for split,colour in [('train','#2471a3'),('calibration','#b5c9d6'),('test','#d28b32')]:
        count=grouped.get(split,pd.Series(0,index=grouped.index)).to_numpy()
        ax.bar(np.arange(len(count)),count,bottom=bottom,color=colour,label=split)
        bottom+=count
    ticks=np.unique(np.r_[0,np.arange(0,len(grouped),5),len(grouped)-1])
    ax.set_xticks(ticks,[grouped.index[i] for i in ticks],rotation=15)
    ax.set_ylabel('Journeys');ax.set_title(city+' · local prediction dates')
axes[0].legend(ncol=3);show_figure('02_city_calendars')
interpretation('Every panel has its own calendar. We join each journey to weather from that city and its own UTC prediction hour. We pool feature–outcome examples; we never join a 2008 San Francisco trip to 2014 Porto weather. Xi’an orange dates are the unseen-city test; its blue/grey data support the later local reference only.')

fig,axes=plt.subplots(1,2,figsize=(12,4.7))
for city in CITIES:
    test=data[city].loc[data[city].split=='test']
    axes[0].hist(test.remaining_min,bins=np.arange(3,59,2),weights=np.ones(len(test))/len(test),
        histtype='step',lw=2,label=f'{city} (n={len(test):,})',color=COLOURS[city])
    sorted_cadence=np.sort(trips[city].gps_cadence_median_s.to_numpy())
    axes[1].plot(sorted_cadence,np.arange(1,len(sorted_cadence)+1)/len(sorted_cadence),label=city,color=COLOURS[city])
axes[0].set(xlabel='Actual remaining time at 3 min (minutes)',ylabel='Fraction of test journeys per 2-minute bin',title='Different outcome mixtures')
axes[1].set(xlabel='Median source GPS spacing (seconds)',ylabel='Cumulative fraction of qualified journeys',title='Different observation cadences')
for ax in axes:ax.yaxis.set_major_formatter(PercentFormatter(1));ax.legend(fontsize=9)
show_figure('03_duration_and_cadence')
interpretation('Tall short-duration bins explain why overall MAE can hide long-trip failures. Normalized frequencies compare shapes, not taxi demand. Cadence differences survive common checkpoint sampling and can alter inferred speed. Chengdu has no long-band test episodes; a missing comparison is not a zero error.')

fig,axes=plt.subplots(1,3,figsize=(13,4.8))
for ax,column,label in zip(axes,['temperature_2m','precipitation','wind_speed_10m'],['Temperature (°C)','Hourly precipitation (mm)','Wind speed (km/h)']):
    ax.boxplot([data[c].loc[data[c].split=='test',column].to_numpy() for c in CITIES],tick_labels=CITIES,
        showfliers=False,patch_artist=True,boxprops={'facecolor':'#c2d1dd'})
    ax.set_ylabel(label);ax.set_title('Weather at test prediction states');ax.tick_params(axis='x',rotation=20)
show_figure('03b_weather_context')
display(pd.DataFrame([{'city':c,'test_states':len(data[c].loc[data[c].split=='test']),
    'wet_test_fraction':(data[c].loc[data[c].split=='test','precipitation']>0).mean(),
    'distinct_test_weather_hours':data[c].loc[data[c].split=='test','hour_utc'].nunique()} for c in CITIES]))
interpretation('Boxes show the median and central half of journey-level weather values; whiskers follow the usual 1.5-IQR rule and outliers are hidden. Repeated journeys share weather hours, so they are not independent weather observations. Seasonal/date differences are confounded with city. These graphs establish weather exposure, not weather’s causal effect on travel time.')

fig,ax=plt.subplots(figsize=(12,4.6))
diagnostics=['remaining_straight_km','prefix_speed_kmh','stop_fraction','observation_age_s','temperature_2m','precipitation','wind_speed_10m']
median=source_train[diagnostics].median();iqr=source_train[diagnostics].quantile(.75)-source_train[diagnostics].quantile(.25)
iqr=iqr.replace(0,1) # Avoid division by zero for a diagnostic constant feature.
matrix=np.vstack([((data[c].loc[data[c].split=='test',diagnostics].median()-median)/iqr).to_numpy() for c in CITIES])
im=ax.imshow(matrix,cmap='RdBu_r',vmin=-3,vmax=3,aspect='auto')
ax.set_yticks(range(4),CITIES);ax.set_xticks(range(len(diagnostics)),[s.replace('_','\n') for s in diagnostics],fontsize=9)
for row in range(4):
    for col in range(len(diagnostics)):ax.text(col,row,f'{matrix[row,col]:+.1f}',ha='center',va='center',fontsize=10)
fig.colorbar(im,ax=ax,label='Median difference / source-training IQR (colour clipped at ±3)')
ax.set_title('Feature shift relative to source training; target statistics do not fit the model')
show_figure('04_feature_shift')
interpretation('Each number measures a city test median relative to the source-training centre and spread. This is a descriptive shift diagnostic. Quantile trees use the physical-unit features directly and need no z-score fitting. An unusual rain or speed mixture can explain poor transfer, but this plot cannot establish a causal explanation.')

fig,ax=plt.subplots(figsize=(10,4.8))
reject_keys=['duration_outside_scope','nonmonotone_or_gap_gt120s','gps_jump_gt150kmh','insufficient_prefix','split_boundary_excluded']
remaining=audits[TARGET]['released_trajectories'];counts=[remaining]
for key in reject_keys: remaining-=audits[TARGET].get(key,0);counts.append(remaining)
assert remaining==len(trips[TARGET])
names=['Released trajectories','After 6–60 min scope','After cadence checks','After GPS-jump checks','After prefix checks','After split-boundary checks']
ax.barh(names[::-1],counts[::-1],color=['#8a4b95']+['#b9cad5']*5)
for i,n in enumerate(counts[::-1]):ax.text(n+500,i,f'{n:,}',va='center')
ax.set_xlim(0,counts[0]*1.16);ax.set(xlabel='Trajectory count retained after each rule',title='Xi’an cohort accounting: explicit exclusions shape the benchmark')
show_figure('04b_xian_cleaning_audit')
interpretation('Exclusions are sequential and counted once per rejected journey. GPS duplicate removal affects rows, not an extra journey exclusion. This cleaned population is the benchmark; performance cannot be extrapolated to omitted very short, very long or poorly observed trajectories. The audit records 42,959 fractional-second timestamps, floored to whole seconds for the common clock, and 33,131 repeated trip/second rows retained once.')

# SECTION maps
def geographic_example(ax,city,journey,forecast_row=None):
    """Plot actual projected coordinates with equal spatial scale and truthful context."""
    xy=np.column_stack([journey.x,journey.y])/1000
    elapsed=np.asarray(journey.times);past=elapsed<=180
    low=xy.min(axis=0)-.6;high=xy.max(axis=0)+.6
    if city in SOURCE_CITIES:
        roads=road_context[city]
        bounds=roads.bounds
        road_subset=roads.loc[(bounds.maxx>=low[0]*1000)&(bounds.minx<=high[0]*1000)&
            (bounds.maxy>=low[1]*1000)&(bounds.miny<=high[1]*1000)]
        segments=[]
        for geo in road_subset.geometry:
            if geo.geom_type=='LineString':segments.append(np.asarray(geo.coords)/1000)
            elif geo.geom_type=='MultiLineString':segments.extend(np.asarray(g.coords)/1000 for g in geo.geoms)
        ax.add_collection(LineCollection(segments,colors='#d1d8de',linewidths=.45))
    else:
        centres=pd.read_parquet(DATA/'Xi_an_road_centres.parquet')
        x,y=TRANSFORMERS[city].transform(centres.road_lng,centres.road_lat)
        ax.scatter(np.asarray(x)/1000,np.asarray(y)/1000,s=2,c='#c6cfd6',label='Provider road centres')
    # Display the held-out future as a dashed line; it is never a model feature.
    last=np.flatnonzero(past)[-1]
    ax.plot(xy[last:,0],xy[last:,1],'--',color='#727e88',lw=1.4,label='Recorded later path (evaluation)')
    ax.plot(xy[past,0],xy[past,1],color='#1478b2',lw=2.7,label='Observed first 3 min')
    checkpoint_indices=np.searchsorted(elapsed,np.arange(0,181,60),side='right')-1
    ax.scatter(xy[checkpoint_indices,0],xy[checkpoint_indices,1],s=28,facecolors='white',edgecolors='#1478b2',zorder=3,
        label='Past checkpoints used by model')
    ax.scatter(*xy[0],marker='o',s=50,c='#1478b2',edgecolors='white',zorder=4,label='Start')
    ax.scatter(*xy[last],marker='s',s=55,c='#e18c20',edgecolors='white',zorder=4,label='Latest past GPS')
    ax.scatter(*xy[-1],marker='*',s=150,c='#a23457',zorder=4,label='Assumed known goal')
    ax.set_xlim(low[0],high[0]);ax.set_ylim(low[1],high[1]);ax.set_aspect('equal')
    ax.set_xlabel('UTM easting (km)');ax.set_ylabel('UTM northing (km)')
    title=city+' · recorded episode '+journey.trip_id.split(':')[-1]
    if forecast_row is not None:title+=f'\nActual remaining {forecast_row.remaining_min:.1f} min; ETA {forecast_row.eta_min:.1f} min'
    ax.set_title(title,fontsize=11)

fig,axes=plt.subplots(2,2,figsize=(12,11))
for ax,city in zip(axes.flat,CITIES):
    test=trips[city].loc[trips[city].split=='test'].sort_values('trip_id')
    # Choose the duration closest to that city's median, not the best prediction.
    idx=(test.duration_min-test.duration_min.median()).abs().idxmin()
    geographic_example(ax,city,test.loc[idx])
handles,labels=axes[-1,-1].get_legend_handles_labels()
fig.legend(handles,labels,loc='outside lower center',ncol=3,fontsize=9)
show_figure('05_observed_paths_four_cities')
interpretation('Blue shows available past observations; white circles mark the four past checkpoints used by the model. Dashed grey connects later recorded GPS positions for evaluation, not an exact turn-by-turn street path. The star is the recorded endpoint treated as supplied. Xi’an grey dots are published road centres, not a reconstructed road network. UTM gives local distances; city axes do not share an origin. Road vintages and undocumented Chinese coordinate conventions limit map-alignment claims.')

# Source-only forecasts for all four test populations, useful for common-scale comparisons and queries.
pooled_predictions={};pooled_atoms={}
for city in CITIES:
    test=data[city].loc[data[city].split=='test']
    if city==TARGET: f,v,w=primary,values,masses
    else:
        raw,v,w=frozen['model'].predict(test)
        f=apply_calibration(raw,frozen['correction'],frozen['isotonic'])
    pooled_predictions[city]=f;pooled_atoms[city]=(v,w)

fig,axes=plt.subplots(2,2,figsize=(12,10))
from matplotlib.ticker import MaxNLocator
for ax,city in zip(axes.flat,CITIES):
    f=pooled_predictions[city]
    geographic=data[city].set_index('trip_id').loc[f.trip_id]
    points=ax.scatter(geographic.current_lon,geographic.current_lat,c=f.abs_error_min,s=8,
        cmap='magma',vmin=0,vmax=15,alpha=.6,rasterized=True)
    ax.set_xlabel('Longitude (degrees)');ax.set_ylabel('Latitude (degrees)')
    ax.ticklabel_format(style='plain',useOffset=False,axis='both')
    ax.xaxis.set_major_locator(MaxNLocator(2 if city=='San Francisco' else 4));ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.set_aspect(1/np.cos(np.deg2rad(geographic.current_lat.median())))
    ax.set_title(f'{city} · {len(f):,} test prediction locations')
fig.colorbar(points,ax=axes.ravel().tolist(),label='Absolute ETA error (minutes; colour capped at 15)')
show_figure('06_error_geography')
interpretation('Each point is the latest past GPS position for one test journey under the same frozen pooled model. Bright locations have larger ETA errors. Dense sampling and overlapping points affect appearance; this map cannot establish that a road or neighbourhood caused the error. GPS paths and weather are historical, not live traffic observations.')

# SECTION model_visuals
fig,axes=plt.subplots(1,2,figsize=(12,4.8))
porto_train=data['Porto'].loc[data['Porto'].split=='train']
curve,counts,smooth=duration_weights(porto_train)
centres=(EDGES[:-1]+EDGES[1:])/2
axes[0].bar(centres,counts,width=1.7,color='#b9cedc',label='Actual training counts')
axes[0].plot(centres,smooth,color='#2471a3',label='Smoothed counts')
axes[0].set(xlabel='Remaining-time training bin (min)',ylabel='Training journeys',title='Porto imbalance is visible before learning')
axes[0].legend()
axes[1].plot(centres,curve,color='#bf7523',lw=2);axes[1].axhline(1,color='#7e8b95',ls='--')
axes[1].set(xlabel='Remaining-time training bin (min)',ylabel='Loss multiplier before mean normalization',title='Soft weights emphasize rarer labels')
show_figure('07_imbalance_weights')
interpretation('The left panel uses training labels only. The right panel is the fixed smoothed inverse-frequency rule, with bounded weights. Test records keep their natural frequencies. A long-trip improvement is meaningful only alongside overall error and conditional coverage; we do not know the true duration when predicting a live trip.')

fig,axes=plt.subplots(1,3,figsize=(13,4.8))
models=['natural','balanced','corrected'];labels=['Natural','Weighted','Prior-corrected'];colours=['#2471a3','#bf7523','#8a4b95']
for i,(metric,title) in enumerate([('MAE_min','Porto overall ETA error'),('MAE_min','Porto ≥20-min remaining error'),('coverage_80','Porto ≥20-min interval coverage')]):
    nums=[]
    for name in models:
        f=local_predictions[('Porto',name)]
        if i>0:f=f.loc[f.remaining_min>=20]
        nums.append(metrics(f)[metric])
    axes[i].bar(labels,nums,color=colours)
    for j,value in enumerate(nums):axes[i].text(j,value,f'{value:.1%}' if i==2 else f'{value:.2f}',ha='center',va='bottom')
    axes[i].set_title(title,fontsize=12);axes[i].tick_params(axis='x',rotation=20)
    axes[i].set_ylabel('Coverage fraction' if i==2 else 'MAE (minutes)')
    axes[i].set_ylim(0,max(nums)*1.2 if i<2 else 1)
    if i==2:axes[i].axhline(.8,color='#a23457',ls='--',label='Nominal 80%');axes[i].yaxis.set_major_formatter(PercentFormatter(1));axes[i].legend()
show_figure('08_porto_imbalance_tradeoff')
interpretation('Weighting reduces long-trip median error, but the overall population can pay a cost and long-trip intervals still miss their advertised coverage. This supports a tradeoff study rather than a claim that balancing solves calibration. Prior correction approximates the changed target-frequency distribution and is judged separately.')

fig,axes=plt.subplots(1,3,figsize=(13,4.8))
target_names=list(target_predictions);short_names=['Source prior','Three-city transfer','Xi’an local']
for ax,metric,title in zip(axes,['MAE_min','CRPS_min','coverage_80'],['Median ETA error','Whole-distribution error','Adjusted 80% coverage']):
    nums=target_metrics[metric].to_numpy();ax.bar(short_names,nums,color=['#a8b8c4','#8a4b95','#4d8065'])
    for i,num in enumerate(nums):ax.text(i,num,f'{num:.1%}' if metric=='coverage_80' else f'{num:.2f}',ha='center',va='bottom')
    ax.set_title(title);ax.tick_params(axis='x',rotation=22)
    ax.set_ylabel('Coverage fraction' if metric=='coverage_80' else 'Minutes')
    ax.set_ylim(0,1 if metric=='coverage_80' else max(nums)*1.2)
    if metric=='coverage_80':ax.axhline(.8,color='#a23457',ls='--');ax.yaxis.set_major_formatter(PercentFormatter(1))
show_figure('09_fourth_city_comparison')
interpretation('All bars evaluate the same later Xi’an journeys. The prior ignores features; transfer uses only the three source cities; the local reference uses earlier Xi’an labels. Lower MAE and CRPS are better. Coverage should be read with interval width: a wide interval can cover more outcomes without giving a useful deadline probability.')

fig,axes=plt.subplots(1,2,figsize=(12,5))
bands=['3–<10 min','10–<20 min','20–57 min']
for name,label,colour in zip(target_names,short_names,['#a8b8c4','#8a4b95','#4d8065']):
    b=target_bands.loc[target_bands.model==name].set_index('duration_bin').reindex(bands)
    axes[0].plot(range(3),b.MAE_min,marker='o',label=label,color=colour)
    axes[1].plot(range(3),b.coverage_80,marker='o',label=label,color=colour)
for ax in axes:ax.set_xticks(range(3),bands);ax.set_xlabel('Actual remaining-time band (retrospective)');ax.legend()
axes[0].set(ylabel='MAE (minutes)',title='Xi’an errors by duration')
axes[1].set(ylabel='Coverage fraction',title='Xi’an reliability by duration',ylim=(0,1))
axes[1].axhline(.8,color='#a23457',ls='--');axes[1].yaxis.set_major_formatter(PercentFormatter(1))
show_figure('10_fourth_city_duration')
display(target_bands[['model','duration_bin','test_trips','MAE_min','coverage_80','width_min']].round(3))
interpretation('Bands use the actual outcome to audit fairness across trip lengths; they cannot gate a live forecast. Check the count table before trusting a sparse tail. Overall reliability can look acceptable while one duration band is badly undercovered.')

# SECTION probability_visuals
def wilson(successes,total):
    """Descriptive binomial interval; not a dependence-robust confidence interval."""
    z=1.96;p=successes/total;den=1+z*z/total
    centre=(p+z*z/(2*total))/den
    half=z*np.sqrt(p*(1-p)/total+z*z/(4*total*total))/den
    return centre-half,centre+half

fig,axes=plt.subplots(1,2,figsize=(12,5))
reliability_rows=[]
for city in CITIES:
    f=pooled_predictions[city].copy()
    # Equal-width probability bins reveal event-calibration errors; count each bin.
    f['prob_bin']=pd.cut(f.prob,np.linspace(0,1,9),include_lowest=True)
    rows=[]
    for band,g in f.groupby('prob_bin',observed=True):
        low,high=wilson(g.deadline_observed.sum(),len(g))
        rows.append({'city':city,'probability_bin':str(band),'n':len(g),'predicted':g.prob.mean(),
            'observed':g.deadline_observed.mean(),'low':low,'high':high})
    r=pd.DataFrame(rows);reliability_rows.extend(rows)
    axes[0].errorbar(r.predicted,r.observed,yerr=np.maximum(0,np.vstack([r.observed-r.low,r.high-r.observed])),marker='o',
        color=COLOURS[city],label=city,capsize=2)
    sorted_error=np.sort(f.signed_error_min)
    axes[1].plot(sorted_error,np.arange(1,len(f)+1)/len(f),label=city,color=COLOURS[city])
axes[0].plot([0,1],[0,1],'--',color='#737f88');axes[0].set(xlabel='Mean calibrated P(arrival ≤10 min)',ylabel='Observed arrival fraction',title='Deadline reliability under one frozen model',xlim=(0,1),ylim=(0,1))
axes[1].axvline(0,color='#737f88',ls='--');axes[1].set(xlabel='Predicted median − actual remaining time (minutes)',ylabel='Cumulative fraction',title='Signed error exposes late-arrival underprediction',xlim=(-30,20))
for ax in axes:ax.legend();ax.yaxis.set_major_formatter(PercentFormatter(1))
show_figure('11_deadline_reliability_and_bias')
pd.DataFrame(reliability_rows).to_csv(FINAL/'reliability_bins.csv',index=False)
display(pd.DataFrame(reliability_rows).pivot(index='probability_bin',columns='city',values='n').fillna(0).astype(int))
interpretation('Points below the diagonal promise arrivals too often; points above it are conservative. Error bars are descriptive Wilson intervals treating journeys as independent, and may be too narrow under day/vehicle dependence. Negative signed error means the ETA was too optimistic. The isotonic map was learned from source calibration only, so Xi’an directly tests its portability.')

# Pick reproducible examples by outcome band, never by best accuracy.
example_ids=[]
for band in bands:
    eligible=primary.loc[primary.duration_bin==band].sort_values('trip_id')
    if len(eligible):example_ids.append(eligible.iloc[len(eligible)//2].trip_id)
fig,axes=plt.subplots(len(example_ids),2,figsize=(12,5*len(example_ids)),squeeze=False)
for (ax_map,ax_cdf),identifier in zip(axes,example_ids):
    index=int(np.flatnonzero(primary.trip_id.to_numpy()==identifier)[0])
    row=primary.iloc[index]
    journey=trips[TARGET].set_index('trip_id',drop=False).loc[identifier]
    geographic_example(ax_map,TARGET,journey,row)
    v,w=values[index],masses[index]
    ax_cdf.step(np.r_[0,v,57],np.r_[0,np.cumsum(w),1],where='post',color='#8a4b95',label='Raw finite CDF')
    ax_cdf.axvline(row.remaining_min,color='#52794f',label=f'Recorded remaining {row.remaining_min:.1f} min')
    ax_cdf.axvline(row.eta_min,color='#2471a3',ls='--',label=f'Median ETA {row.eta_min:.1f} min')
    ax_cdf.axvline(10,color='#bf7523',ls=':',label='Query deadline: 10 min')
    ax_cdf.axvspan(row.low,row.high,color='#b8cbd8',alpha=.35,label='Adjusted 80% interval')
    ax_cdf.set(xlabel='Remaining time (minutes)',ylabel='P(T ≤ time)',ylim=(0,1.02),xlim=(0,max(20,row.remaining_min+5,row.high+2)))
    ax_cdf.set_title(f'Raw P(T≤10)={row.prob_raw:.2f}; source-calibrated event P={row.prob:.2f}')
    ax_cdf.legend(fontsize=9);ax_cdf.yaxis.set_major_formatter(PercentFormatter(1))
handles,labels=axes[-1,0].get_legend_handles_labels()
fig.legend(handles,labels,loc='outside lower center',ncol=3,fontsize=9)
show_figure('12_map_to_probability_examples')
interpretation('Read each row from map to time distribution: blue past movement supplies features, the finite CDF estimates arrival likelihood, and the green line reveals the recorded outcome. The adjusted interval and calibrated ten-minute probability are separate source-derived adjustments; they are not a calibrated full CDF. No coloured line claims to be a predicted future street path.')

# SECTION query_database
def build_query_database(path,states,atom_values,atom_masses):
    """Store temporal uncertainty, deterministic locations and exact fixed-deadline CDF sums."""
    started=time.perf_counter()
    connection=sqlite3.connect(path)
    states.to_sql('states',connection,if_exists='replace',index=False)
    n,k=atom_values.shape
    atoms=pd.DataFrame({'trip_id':np.repeat(states.trip_id.to_numpy(),k),
        'time_min':atom_values.ravel(),'mass':atom_masses.ravel()})
    atoms.to_sql('atoms',connection,if_exists='replace',index=False)
    # Each cached value is EXACT for this 13-atom distribution at the stated deadline.
    # For a different deadline, calculate a new sum rather than silently interpolate.
    cache=pd.concat([pd.DataFrame({'trip_id':states.trip_id.to_numpy(),'deadline_min':deadline,
        'p_raw':(atom_masses*(atom_values<=deadline)).sum(axis=1)}) for deadline in [5.,10.,15.,20.]],ignore_index=True)
    cache.to_sql('deadline_cache',connection,if_exists='replace',index=False)
    connection.execute('CREATE UNIQUE INDEX IF NOT EXISTS state_id ON states(trip_id)')
    connection.execute('CREATE INDEX IF NOT EXISTS state_city_goal ON states(city,goal_lon,goal_lat)')
    connection.execute('CREATE INDEX IF NOT EXISTS atom_trip ON atoms(trip_id)')
    connection.execute('CREATE INDEX IF NOT EXISTS deadline_probability ON deadline_cache(deadline_min,p_raw,trip_id)')
    # A region-first join needs an exact per-forecast lookup; the probability-range
    # index alone can otherwise be scanned again for every candidate forecast.
    connection.execute('CREATE UNIQUE INDEX IF NOT EXISTS cache_forecast_deadline ON deadline_cache(trip_id,deadline_min)')
    connection.execute('CREATE INDEX IF NOT EXISTS calibrated_event_probability ON states(city,p_cal10)')
    connection.commit()
    return connection,{'states':n,'atoms':n*k,'cached_deadline_values':len(cache),
        'build_seconds':time.perf_counter()-started,'bytes':path.stat().st_size}

FULL_SQL='''SELECT s.trip_id,
    SUM(CASE WHEN a.time_min <= ? THEN a.mass ELSE 0 END) AS p_raw
FROM states AS s JOIN atoms AS a ON a.trip_id=s.trip_id
WHERE s.city=? AND s.goal_lon BETWEEN ? AND ? AND s.goal_lat BETWEEN ? AND ?
GROUP BY s.trip_id HAVING p_raw >= ? - 1e-12'''
CACHE_SQL='''SELECT s.trip_id,c.p_raw
FROM deadline_cache AS c JOIN states AS s ON s.trip_id=c.trip_id
WHERE c.deadline_min=? AND s.city=?
    AND s.goal_lon BETWEEN ? AND ? AND s.goal_lat BETWEEN ? AND ?
    AND c.p_raw >= ? - 1e-12'''
CALIBRATED_SQL='''SELECT trip_id,p_cal10 FROM states
WHERE city=? AND goal_lon BETWEEN ? AND ? AND goal_lat BETWEEN ? AND ? AND p_cal10>=?'''

all_forecasts=pd.concat([pooled_predictions[c] for c in CITIES],ignore_index=True)
all_features=pd.concat([data[c].loc[data[c].split=='test'] for c in CITIES],ignore_index=True).set_index('trip_id')
positions=all_features.loc[all_forecasts.trip_id]
states=all_forecasts[['city','trip_id','remaining_min']].copy()
states['p_cal10']=all_forecasts.prob
for column in ['current_lon','current_lat','goal_lon','goal_lat']: states[column]=positions[column].to_numpy()
query_values=np.vstack([pooled_atoms[c][0] for c in CITIES])
query_masses=np.vstack([pooled_atoms[c][1] for c in CITIES])
connection,query_build=build_query_database(FINAL/'arrival_query_lab.sqlite',states,query_values,query_masses)
display(pd.DataFrame([query_build]))
display(Markdown('**Direct atom-sum query**\n```sql\n'+FULL_SQL+'\n```\n**Exact cached-deadline query**\n```sql\n'+CACHE_SQL+'\n```'))

query_rows=[];query_examples={};max_query_difference=0.
for city in CITIES:
    lo,la,hi,ha=CITY[city]['bbox']
    params=(10.,city,lo,hi,la,ha,.8)
    direct=dict(connection.execute(FULL_SQL,params).fetchall())
    cached=dict(connection.execute(CACHE_SQL,params).fetchall())
    assert set(direct)==set(cached)
    if direct:max_query_difference=max(max_query_difference,max(abs(direct[k]-cached[k]) for k in direct))
    # Main class demonstration uses the source-calibrated ten-minute event.
    selected=pd.read_sql_query(CALIBRATED_SQL,connection,params=(city,lo,hi,la,ha,.8))
    evaluated=selected.merge(pooled_predictions[city][['trip_id','deadline_observed']],on='trip_id',validate='one_to_one')
    query_examples[city]=evaluated
    query_rows.append({'city':city,'all_test_states':int((states.city==city).sum()),'selected_p_at_least_80pct':len(evaluated),
        'mean_predicted_arrival_probability':float(evaluated.p_cal10.mean()),
        'observed_arrival_fraction':float(evaluated.deadline_observed.mean())})
query_outcomes=pd.DataFrame(query_rows)
query_outcomes.to_csv(FINAL/'query_outcomes.csv',index=False)
display(query_outcomes.round(4))
display(pd.DataFrame(connection.execute('EXPLAIN QUERY PLAN '+CACHE_SQL,params).fetchall(),columns=['id','parent','unused','plan']))

# SECTION query_benchmark
def measure_query(connection,sql,parameters,repetitions=15):
    """Time execute + complete row fetch; warm cached single-process local benchmark."""
    for _ in range(3): connection.execute(sql,parameters).fetchall()
    samples=[];count=0
    for _ in range(repetitions):
        started=time.perf_counter_ns()
        result=connection.execute(sql,parameters).fetchall()
        samples.append((time.perf_counter_ns()-started)/1_000_000)
        count=len(result)
    return {'p50_ms':float(np.median(samples)),'p95_ms':float(np.quantile(samples,.95)),
        'repetitions':repetitions,'fetched_rows':count}

benchmark_rows=[];benchmark_build=[]
target_positions=states.loc[states.city==TARGET].index.to_numpy()
rng=np.random.default_rng(SEED)
target_positions=rng.permutation(target_positions) # Outcome-independent nested benchmark samples.
lo,la,hi,ha=CITY[TARGET]['bbox']
for size in sorted(set([min(1000,len(target_positions)),min(5000,len(target_positions)),len(target_positions)])):
    ids=target_positions[:size]
    bench,build=build_query_database(FINAL/f'benchmark_{size}.sqlite',states.loc[ids].reset_index(drop=True),query_values[ids],query_masses[ids])
    benchmark_build.append(build)
    # Same semantics and complete result fetch for both methods; randomized method order.
    for deadline in [5.,10.,15.,20.]:
        params=(deadline,TARGET,lo,hi,la,ha,.8)
        direct=dict(bench.execute(FULL_SQL,params).fetchall());cached=dict(bench.execute(CACHE_SQL,params).fetchall())
        assert direct.keys()==cached.keys()
        assert all(abs(direct[k]-cached[k])<1e-10 for k in direct)
        methods=[('Direct atom sum',FULL_SQL),('Indexed deadline cache',CACHE_SQL)]
        rng.shuffle(methods)
        for name,sql in methods:
            benchmark_rows.append({'forecast_states':size,'deadline_min':deadline,'method':name,**measure_query(bench,sql,params)})
    bench.close()
benchmarks=pd.DataFrame(benchmark_rows)
benchmarks.to_csv(FINAL/'query_benchmarks.csv',index=False)
save_json(FINAL/'query_build_costs.json',{'full_database':query_build,'benchmark_databases':benchmark_build,
    'raw_query_max_difference':max_query_difference,'semantics':'Exact raw 13-atom CDF for fixed deadline; calibrated ten-minute event reported separately.',
    'conditions':'Local SQLite; 3 warmups, 15 execute+fetch repetitions; no concurrency or network; each method returns the same IDs and probabilities.'})
display(benchmarks.round(3))
connection.close()

# SECTION query_visuals
fig,axes=plt.subplots(1,2,figsize=(12,5))
for method,colour in [('Direct atom sum','#2471a3'),('Indexed deadline cache','#bf7523')]:
    selected=benchmarks.loc[(benchmarks.method==method)&(benchmarks.deadline_min==10)].sort_values('forecast_states')
    axes[0].plot(selected.forecast_states,selected.p50_ms,marker='o',color=colour,label=method+' p50')
    axes[0].plot(selected.forecast_states,selected.p95_ms,marker='.',ls='--',color=colour,label=method+' p95')
axes[0].set(xlabel='Stored Xi’an forecast states (count)',ylabel='Execute + fetch latency (ms)',title='Exact ten-minute probability selection')
axes[0].legend(fontsize=9)
x=np.arange(4);width=.35
axes[1].bar(x-width/2,query_outcomes.mean_predicted_arrival_probability,width,color='#8a4b95',label='Mean promised probability')
axes[1].bar(x+width/2,query_outcomes.observed_arrival_fraction,width,color='#52794f',label='Observed arrival fraction')
axes[1].set_xticks(x,CITIES,rotation=18);axes[1].set(ylabel='Arrival within 10 min (fraction)',title='Query: select calibrated P≥80%',ylim=(0,1))
axes[1].yaxis.set_major_formatter(PercentFormatter(1));axes[1].legend(fontsize=9,loc='upper center',bbox_to_anchor=(.5,-.25))
show_figure('13_query_speed_and_reliability')
interpretation('Left: caching identical finite-distribution sums trades preparation/storage for faster repeated fixed-deadline queries; both methods fetch every selected row. It excludes model inference and measures a warm local SQLite workload, not production throughput. Right: a fast query can still return poorly calibrated forecasts. Compare promised versus observed arrivals in the selected population, especially Xi’an.')

fig,ax=plt.subplots(figsize=(9,7))
from matplotlib.ticker import MaxNLocator
target_states=states.loc[states.city==TARGET].copy()
picked=set(query_examples[TARGET].trip_id)
selected=target_states.trip_id.isin(picked)
ax.scatter(target_states.goal_lon[~selected],target_states.goal_lat[~selected],s=5,c='#bbc8d2',alpha=.35,label='Other recorded endpoints')
ax.scatter(target_states.goal_lon[selected],target_states.goal_lat[selected],s=8,c='#8a4b95',alpha=.45,label='Selected: calibrated P(arrival≤10 min)≥80%')
ax.set_aspect(1/np.cos(np.deg2rad(target_states.goal_lat.median())))
ax.set(xlabel='Known-goal longitude (degrees)',ylabel='Known-goal latitude (degrees)',title='Xi’an: which endpoint forecasts does the query retrieve?')
ax.ticklabel_format(style='plain',useOffset=False,axis='both')
ax.xaxis.set_major_locator(MaxNLocator(5));ax.yaxis.set_major_locator(MaxNLocator(5))
ax.legend(fontsize=9,loc='upper center',bbox_to_anchor=(.5,-.12));show_figure('14_query_geography')
interpretation('This is a geographic view of query results for historical forecast states. The destination filter is deterministic because the goal is assumed known. It is not a probabilistic location model, taxi supply count, or a recommendation to send a vehicle to these points. Arrival risk comes from the temporal distribution stored in SQL.')

# SECTION final_checks
day_rows=[]
for city,f in pooled_predictions.items():
    for day,g in f.groupby('day'):day_rows.append({'city':city,'day':day,**metrics(g)})
pd.DataFrame(day_rows).to_csv(FINAL/'daily_transfer_metrics.csv',index=False)
checks={'source_artifacts_match_pre_target_freeze':all(checksum(ROOT/name)==digest for name,digest in freeze['files'].items()),
    'fourth_city_has_test_outcomes':len(primary)>0,'fourth_city_absent_from_source_training':TARGET not in set(source_train.city),
    'source_feature_rebuild_matches':all(value<1e-9 for value in parity.values()),
    'past_only_predictors':all((d.max_prefix_time_s<=180).all() for d in data.values()),
    'complete_predictor_rows':all(d[FEATURES].notna().all().all() for d in data.values()),
    'unique_forecast_identifiers':not states.trip_id.duplicated().any(),
    'normalized_temporal_masses':all(np.allclose(w.sum(axis=1),1) for _,w in pooled_atoms.values()),
    'exact_probability_query_equivalence':max_query_difference<1e-10,
    'whole_journey_splits_disjoint':all(not d.loc[d.split=='train','trip_id'].isin(d.loc[d.split!='train','trip_id']).any() for d in data.values()),
    'chronological_prediction_order':all(d.loc[d.split=='train','prediction_utc'].max()<d.loc[d.split=='calibration','prediction_utc'].min()
        and d.loc[d.split=='calibration','prediction_utc'].max()<d.loc[d.split=='test','prediction_utc'].min() for d in data.values()),
    'label_not_a_predictor':'remaining_min' not in FEATURES and 'duration_min' not in FEATURES}
run={'completed_utc':datetime.now(timezone.utc).isoformat(),'elapsed_seconds':time.perf_counter()-RUN_START,
    'checks':checks,'fourth_city_evaluated':True,'source_training_seconds':training_seconds,
    'frozen_target_inference_seconds':inference_seconds,'inference_states_per_second':len(primary)/inference_seconds,
    'target_test_dates':sorted(primary.day.unique()),'fourth_city_metrics':target_metrics.to_dict(orient='records'),
    'target_first_evaluation_file':'first_target_evaluation.json','source_freeze_file':'../fourth_city_source_freeze.json',
    'feature_sha256':{city:checksum(DATA/(slug(city)+'_features.parquet')) for city in CITIES},
    'new_methodology_status':'Frozen source settings and primary model; retrospective development analysis; no Xi’an-based source retuning.'}
save_json(FINAL/'run_metadata.json',run)
assert all(checks.values()), 'Investigation integrity check failed'
display(pd.DataFrame({'Integrity check':list(checks),'Passed':list(checks.values())}))
display(pd.DataFrame([{'Measurement':'Frozen model prediction + scoring','seconds':inference_seconds,'states':len(primary)},
    {'Measurement':'SQL database + cached CDF build','seconds':query_build['build_seconds'],'states':len(states)}]))
print('Complete four-city investigation finished.',flush=True)
