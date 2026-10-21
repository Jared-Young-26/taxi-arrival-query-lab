# Reference register and survey handoff

Paste `SURVEY_ADDITIONS.tex` before the survey’s bibliography closing line and change the label-width argument from `{31}` to `{62}`. Do not add another bibliography environment. `\usepackage{url}` or `hyperref` renders source links. Cite with `\cite{p32}` etc. The group survey itself has not been edited.

# Numbered references — matching the group survey

Existing p1–p31 are reproduced verbatim from the current survey bibliography. New p32–p62 are appendable IEEE-style entries. Papers, datasets and software have distinct roles in the register.

## New methods and sources

**[32]** Y. Yang, K. Zha, Y. Chen, H. Wang, and D. Katabi, “Delving into Deep Imbalanced Regression,” in *Proceedings of the 38th International Conference on Machine Learning*, PMLR, vol. 139, pp. 11842–11851, 2021. [Source](https://proceedings.mlr.press/v139/yang21m.html)

*Use (p32):* Paper: motivates continuous-duration imbalance; capped weighting is a restricted baseline, not DIR reproduction.

**[33]** D. Wang, J. Zhang, W. Cao, J. Li, and Y. Zheng, “When Will You Arrive? Estimating Travel Time Based on Deep Neural Networks,” in *Proceedings of the AAAI Conference on Artificial Intelligence*, vol. 32, no. 1, 2018, doi: 10.1609/aaai.v32i1.11877. [Source](https://ojs.aaai.org/index.php/AAAI/article/view/11877)

*Use (p33):* Paper: trajectory travel-time precedent; complete-path task differs from our past-only remaining-time contract.

**[34]** C. Wang, F. Zhao, H. Zhang, H. Luo, Y. Qin, and Y. Fang, “Fine-Grained Trajectory-based Travel Time Estimation for Multi-city Scenarios Based on Deep Meta-Learning,” *IEEE Transactions on Intelligent Transportation Systems*, 2022, doi: 10.1109/TITS.2022.3145382; author preprint arXiv:2201.08017. [Source](https://arxiv.org/abs/2201.08017)

*Use (p34):* Paper: MetaTTE establishes multi-city adaptation precedent; no published score used as directly comparable baseline.

**[35]** Y. Romano, E. Patterson, and E. J. Candès, “Conformalized Quantile Regression,” in *Advances in Neural Information Processing Systems*, vol. 32, 2019. [Source](https://proceedings.neurips.cc/paper_files/paper/2019/hash/5103c3584b063c431bd1268e9b5e76fb-Abstract.html)

*Use (p35):* Paper: interval calibration; nonnegative empirical expansion used here without exchangeability guarantee under chronological shift.

**[36]** I. Gibbs and E. Candès, “Adaptive Conformal Inference Under Distribution Shift,” in *Advances in Neural Information Processing Systems*, vol. 34, 2021; arXiv:2106.00170. [Source](https://proceedings.neurips.cc/paper/2021/hash/0d441de75945e5acbc865406fc9a2559-Abstract.html)

*Use (p36):* Paper: future online interval adaptation; algorithm not implemented here, and no blanket delayed/conditional/event guarantee claimed.

**[37]** T. Wei, Y. Lin, Z. Zhou, H. Wen, J. Hu, S. Guo, Y. Lin, G. Cong, and H. Wan, “TransferTraj: A Vehicle Trajectory Learning Model for Region and Task Transferability,” in *Advances in Neural Information Processing Systems*, 2025. [Source](https://papers.nips.cc/paper_files/paper/2025/file/9f02b7c937447b6857b21d31d5c344e6-Paper-Conference.pdf)

*Use (p37):* Paper: region/task transfer precedent; not reproduced. Author identities distinguish the two abbreviated Y. Lin names.

**[38]** L. Moreira-Matias, M. Ferreira, J. Mendes-Moreira et al., “Taxi Service Trajectory—Prediction Challenge, ECML PKDD 2015,” UCI Machine Learning Repository, dataset, 2013, doi: 10.24432/C55W25. [Source](https://archive.ics.uci.edu/dataset/339/taxi+service+trajectory+prediction+challenge+ecml+pkdd+2015)

*Use (p38):* Dataset record: official citation year 2013; donated in 2015. Our January 2014 GPS cohort is a filtered subset, not a release-date inference.

**[39]** M. Piorkowski, N. Sarafijanovic-Djukic, and M. Grossglauser, “CRAWDAD Dataset epfl/mobility (v. 2009-02-24),” CRAWDAD, dataset, 2009, doi: 10.15783/C7J010. [Source](https://doi.org/10.15783/C7J010)

*Use (p39):* Dataset record: author/version metadata verified through the primary DataCite DOI registry; San Francisco occupancy/GPS file obtained through the documented public mirror.

**[40]** DeepTTE authors, “DeepTTE: Data and Source Code,” software and data release. [Online]. Available: https://github.com/UrbComp/DeepTTE. Accessed: Oct. 10, 2026. [Source](https://github.com/UrbComp/DeepTTE)

*Use (p40):* Author release: Chengdu path-window pilot and timestamp fields; README elapsed-unit conflict is documented.

**[41]** UniTE authors, “UniTE: Unified Pipeline and HDF Dataset Format,” software and data documentation. [Online]. Available: https://github.com/Logan-Lin/UniTE. Accessed: Oct. 10, 2026. [Source](https://github.com/Logan-Lin/UniTE)

*Use (p41):* Author schema source: numeric trips/trip_info/road_info. This code citation is distinct from a paper-method citation.

**[42]** Davidham3, “UniTE-xian,” third-party dataset mirror, Hugging Face. [Online]. Available: https://huggingface.co/datasets/Davidham3/UniTE-xian. Accessed: Oct. 10, 2026. [Source](https://huggingface.co/datasets/Davidham3/UniTE-xian)

*Use (p42):* Mirror: actual full Xi’an file source; not an authoritative original release checksum.

**[43]** TrajMamba authors, “TrajMamba: Source Code and Small Xi'an Sample,” software and data release. [Online]. Available: https://github.com/yichenliuzong/TrajMamba. Accessed: Oct. 10, 2026. [Source](https://github.com/yichenliuzong/TrajMamba)

*Use (p43):* Author sample: byte-match supports small-sample compatibility, not authentication of full third-party file.

**[44]** Open-Meteo, “Historical Weather API,” documentation and retrospective weather service. [Online]. Available: https://open-meteo.com/en/docs/historical-weather-api. Accessed: Oct. 10, 2026. [Source](https://open-meteo.com/en/docs/historical-weather-api)

*Use (p44):* Weather acquisition: ERA5, one point per city, each forecast’s own UTC hour. Not a live-weather availability claim.

**[45]** scikit-learn developers, “HistGradientBoostingRegressor,” scikit-learn 1.9.1 documentation. [Online]. Available: https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.HistGradientBoostingRegressor.html. Accessed: Oct. 10, 2026. [Source](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.HistGradientBoostingRegressor.html)

*Use (p45):* Software: quantile-loss histogram gradient boosting; installed version captured in requirements.

**[46]** SQLite developers, “Query Planning,” SQLite documentation. [Online]. Available: https://www.sqlite.org/queryplanner.html. Accessed: Oct. 10, 2026. [Source](https://www.sqlite.org/queryplanner.html)

*Use (p46):* Software: indexed exact-query prototype; no surveyed specialized spatial-index implementation claimed.

**[47]** scikit-learn developers, “IsotonicRegression,” scikit-learn 1.9.1 documentation. [Online]. Available: https://scikit-learn.org/stable/modules/generated/sklearn.isotonic.IsotonicRegression.html. Accessed: Oct. 10, 2026. [Source](https://scikit-learn.org/stable/modules/generated/sklearn.isotonic.IsotonicRegression.html)

*Use (p47):* Software: monotone least-squares event calibration; out-of-range scores clip to fitted endpoints.

**[48]** H. Hersbach et al., “The ERA5 Global Reanalysis,” *Quarterly Journal of the Royal Meteorological Society*, vol. 146, no. 730, pp. 1999–2049, 2020, doi: 10.1002/qj.3803. [Source](https://doi.org/10.1002/qj.3803)

*Use (p48):* Paper/data background: reconstructed weather rather than direct street-local traffic observations.

**[49]** Geofabrik and OpenStreetMap contributors, “Portugal OpenStreetMap Extracts,” road data. [Online]. Available: https://download.geofabrik.de/europe/portugal.html. Accessed: Oct. 10, 2026. [Source](https://download.geofabrik.de/europe/portugal.html)

*Use (p49):* Road context: local archive dated January 1, 2014; current landing-page extract is not substituted for the old file.

**[50]** U.S. Census Bureau, “TIGER Data Products Guide,” road/geographic data documentation. [Online]. Available: https://www.census.gov/programs-surveys/geography/guidance/tiger-data-products-guide.html. Accessed: Oct. 10, 2026. [Source](https://www.census.gov/programs-surveys/geography/guidance/tiger-data-products-guide.html)

*Use (p50):* Road context: 2008 San Francisco/San Mateo county edge archives; explicit vintage.

**[51]** HTP authors, “From GPS Points to Travel Patterns: Flexible and Semantic Trajectory Generation with LLMs—Source Code and Data,” author release. [Online]. Available: https://github.com/slzhou-xy/HTP. Accessed: Oct. 10, 2026. [Source](https://github.com/slzhou-xy/HTP)

*Use (p51):* Road source: Chengdu context geometry only; road vintage and coordinate convention unresolved. LLM method not implemented.

**[52]** P. Joulani, A. Gyorgy, and C. Szepesvari, “Online Learning under Delayed Feedback,” in *Proceedings of the 30th International Conference on Machine Learning*, PMLR, vol. 28, no. 3, pp. 1453–1461, 2013. [Source](https://proceedings.mlr.press/v28/joulani13.html)

*Use (p52):* Paper: motivates completed-label timing in online learning; our scheduled regression does not reproduce the paper meta-algorithms or inherit regret bounds.

**[53]** River contributors, “Progressive Validation,” River author-maintained evaluation implementation. [Online]. Available: https://github.com/online-ml/river/blob/main/river/evaluate/progressive_validation.py. Accessed: Oct. 10, 2026. [Source](https://github.com/online-ml/river/blob/main/river/evaluate/progressive_validation.py)

*Use (p53):* Software/method reference: predict-then-learn with delayed feedback; our notebook implements an explicit daily replay and does not require the River package.

**[54]** Scikit-learn developers, “Ridge,” scikit-learn 1.9.1 documentation. [Online]. Available: https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Ridge.html. Accessed: Oct. 10, 2026. [Source](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Ridge.html)

*Use (p54):* Software: L2-regularized feature-dependent local residual regression with fixed alpha=10; all memory policies use the same family.

**[55]** Scikit-learn developers, “StandardScaler,” scikit-learn 1.9.1 documentation. [Online]. Available: https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.StandardScaler.html. Accessed: Oct. 10, 2026. [Source](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.StandardScaler.html)

*Use (p55):* Software: normalization fitted only on each eligible fitting partition; held-out and future inputs never update its means/scales.

**[56]** A. Vaswani, N. Shazeer, N. Parmar, J. Uszkoreit, L. Jones, A. N. Gomez, L. Kaiser, and I. Polosukhin, “Attention Is All You Need,” in *Advances in Neural Information Processing Systems*, vol. 30, 2017; arXiv:1706.03762. [Source](https://arxiv.org/abs/1706.03762)

*Use (p56):* Paper: supervised temporal self-attention and historical cross-attention construction; this notebook is not a reproduction of the original translation experiments.

**[57]** Z. Zheng, H. Yuan, M. Chen, and S. Wang, “RLER-TTE: An Efficient and Effective Framework for En Route Travel Time Estimation with Reinforcement Learning,” author preprint arXiv:2501.15493, 2025, accepted by SIGMOD 2025. [Source](https://arxiv.org/abs/2501.15493)

*Use (p57):* Paper: close prior work on RL-triggered en-route inference and attention. Its RL policy is not implemented here; attention plus RL alone is not a novelty claim.

**[58]** S. Woo, J. Park, J.-Y. Lee, and I. S. Kweon, “CBAM: Convolutional Block Attention Module,” in *Proceedings of the European Conference on Computer Vision*, pp. 3–19, 2018. [Source](https://openaccess.thecvf.com/content_ECCV_2018/html/Sanghyun_Woo_Convolutional_Block_Attention_ECCV_2018_paper)

*Use (p58):* Paper: channel/spatial refinement adapted in section 28. Compact blocks do not reproduce the original vision experiments; section 27 remains temporal-only.

**[59]** O. Ronneberger, P. Fischer, and T. Brox, “U-Net: Convolutional Networks for Biomedical Image Segmentation,” author preprint arXiv:1505.04597, 2015. [Source](https://arxiv.org/abs/1505.04597)

*Use (p59):* Paper: compact skip-connected spatial encoder/decoder adapted to reconstruct masked known historical movement fields in section 28. No live/future traffic or street-route ground truth is claimed.

**[60]** V. Mnih et al., “Human-level Control through Deep Reinforcement Learning,” *Nature*, vol. 518, pp. 529–533, 2015, doi: 10.1038/nature14236. [Source](https://storage.googleapis.com/deepmind-media/dqn/DQNNaturePaper.pdf)

*Use (p60):* Paper: DQN replay/target-network Bellman learning principle; the notebook uses a small vector-state forecast-refresh problem, not Atari or the full RLER-TTE method.

**[61]** I. Gulrajani and D. Lopez-Paz, “In Search of Lost Domain Generalization,” author preprint arXiv:2007.01434, 2020. [Source](https://arxiv.org/abs/2007.01434)

*Use (p61):* Paper: motivates matched conditions, held-domain evaluation and explicit selection rules. DomainBed is not reproduced; four inspected cities remain exploratory.

**[62]** R. Geirhos et al., “Shortcut Learning in Deep Neural Networks,” *Nature Machine Intelligence*, 2020, doi: 10.1038/s42256-020-00257-z; author preprint arXiv:2004.07780. [Source](https://arxiv.org/abs/2004.07780)

*Use (p62):* Paper: motivates blank/shuffled context, source-only normalization and dataset-specific shortcut audits; those tests cannot prove all shortcuts absent.

## Existing survey bibliography (preserved keys)

**[1]** M. Zhang, S. Chen, C. S. Jensen, B. C. Ooi, and Z. Zhang, “Effectively Indexing Uncertain Moving Objects for Predictive Queries,” in *Proceedings of the VLDB Endowment*, vol. 2, no. 1, pp. 1198–1209, 2009.

**[2]** N. Guo, S. Shekhar, W. Xiong, L. Chen, and N. Jing, “UTSM: A Trajectory Similarity Measure Considering Uncertainty Based on an Amended Ellipse Model,” *ISPRS International Journal of Geo-Information*, vol. 8, no. 11, article 518, 2019.

**[3]** H. Jeung, H. Lu, S. Sathe, and M. L. Yiu, “Managing Evolving Uncertainty in Trajectory Databases,” *IEEE Transactions on Knowledge and Data Engineering*, vol. 26, no. 7, pp. 1692–1705, 2014.

**[4]** S. A. Pedersen, B. Yang, and C. S. Jensen, “Anytime Stochastic Routing with Hybrid Learning,” *Proceedings of the VLDB Endowment*, vol. 13, no. 9, pp. 1555–1567, 2020.

**[5]** M. L. Yiu, N. Mamoulis, X. Dai, Y. Tao, and M. Vaitis, “Efficient Evaluation of Probabilistic Advanced Spatial Queries on Existentially Uncertain Data,” *IEEE Transactions on Knowledge and Data Engineering*, vol. 21, no. 1, pp. 108–122, 2009.

**[6]** M. E. Ali, E. Tanin, R. Zhang, and R. Kotagiri, “Probabilistic Voronoi Diagrams for Probabilistic Moving Nearest Neighbor Queries,” *Data & Knowledge Engineering*, vol. 75, pp. 1–33, 2012.

**[7]** J. Bernad, C. Bobed, and E. Mena, “Uncertain Probabilistic Range Queries on Multidimensional Data,” *Information Sciences*, vol. 537, pp. 334–367, 2020.

**[8]** T. Li, R. Huang, L. Chen, C. S. Jensen, and T. B. Pedersen, “Compression of Uncertain Trajectories in Road Networks,” *Proceedings of the VLDB Endowment*, vol. 13, no. 7, pp. 1050–1063, 2020.

**[9]** A. Züfle, “Probabilistic Counting in Uncertain Spatial Databases Using Generating Functions,” arXiv:2112.06344, 2021.

**[10]** X. Zhang, S. Ray, F. Shoeleh, and R. Lu, “Efficient Contact Similarity Query over Uncertain Trajectories,” in *Proceedings of the 24th International Conference on Extending Database Technology (EDBT)*, pp. 403–408, 2021.

**[11]** A. Züfle, “Uncertain Spatial Data Management: An Overview,” in *Handbook of Big Geospatial Data*, pp. 355–397, 2020.

**[12]** R. Cheng, D. V. Kalashnikov, and S. Prabhakar, “Evaluating Probabilistic Queries over Imprecise Data,” in *Proceedings of ACM SIGMOD*, pp. 551–562, 2003.

**[13]** X. Dai, M. L. Yiu, N. Mamoulis, Y. Tao, and M. Vaitis, “Probabilistic Spatial Queries on Existentially Uncertain Data,” in *Proceedings of the 10th International Symposium on Spatial and Temporal Databases (SSTD)*, pp. 400–417, 2005.

**[14]** T. Bernecker, T. Emrich, H.-P. Kriegel, M. Renz, S. Zankl, and A. Züfle, “Efficient Probabilistic Reverse Nearest Neighbor Query Processing on Uncertain Data,” *Proceedings of the VLDB Endowment*, vol. 4, no. 10, pp. 669–680, 2011.

**[15]** K. Zheng, G. Trajcevski, X. Zhou, and P. Scheuermann, “Probabilistic Range Queries for Uncertain Trajectories on Road Networks,” in *Proceedings of the 14th International Conference on Extending Database Technology (EDBT)*, pp. 283–294, 2011.

**[16]** J. Niedermayer, A. Züfle, T. Emrich, M. Renz, N. Mamoulis, L. Chen, and H.-P. Kriegel, “Probabilistic Nearest Neighbor Queries on Uncertain Moving Object Trajectories,” *Proceedings of the VLDB Endowment*, vol. 7, no. 3, pp. 205–216, 2014.

**[17]** T. Emrich, H.-P. Kriegel, N. Mamoulis, M. Renz, and A. Züfle, “Indexing Uncertain Spatio-Temporal Data,” in *Proceedings of ACM CIKM*, pp. 395–404, 2012.

**[18]** E. Schubert et al., “A Framework for Clustering Uncertain Data,” *Proceedings of the VLDB Endowment*, vol. 8, no. 12, pp. 1976–1979, 2015.

**[19]** H. Liu et al., “RPC: Representative Possible World Based Consistent Clustering Algorithm for Uncertain Data,” *Computer Communications*, vol. 176, pp. 128–137, 2021.

**[20]** Y. Wang, C. Xu, X. Wen, Z. Lai, W. Cao, X. Tao, Z. Wang, J. Li, and J. Xu, “Approximate Aggregate Spatial Queries over Multidimensional Uncertain Databases,” *Journal of Computers*, vol. 36, no. 3, pp. 375–393, 2025.

**[21]** J. Pei et al., “Probabilistic Skylines on Uncertain Data,” in *Proceedings of the 33rd International Conference on Very Large Data Bases (VLDB)*, 2007.

**[22]** P. K. Agarwal et al., “Nearest-Neighbor Searching Under Uncertainty II,” *ACM Transactions on Algorithms*, vol. 13, no. 1, pp. 1–25, 2016.

**[23]** J. Li and H. Wang, “Range Queries on Uncertain Data,” *Theoretical Computer Science*, vol. 609, pp. 32–48, 2016.

**[24]** T. Emrich et al., “Querying Uncertain Spatio-Temporal Data,” in *Proceedings of IEEE ICDE*, pp. 354–365, 2012.

**[25]** H. Li, H. Lu, C. S. Jensen, B. Tang, and M. A. Cheema, “Spatial Data Quality in the Internet of Things: Management, Exploitation, and Prospects,” *ACM Computing Surveys*, vol. 55, no. 3, pp. 1–41, 2022.

**[26]** Z. Huang et al., “A Natural-Language-Based Visual Query Approach of Uncertain Human Trajectories,” *IEEE Transactions on Visualization and Computer Graphics*, vol. 26, no. 1, pp. 1256–1266, 2020.

**[27]** D. Taniar and W. Rahayu, “A Taxonomy for Region Queries in Spatial Databases,” *Journal of Computer and System Sciences*, vol. 81, no. 8, pp. 1508–1531, 2015.

**[28]** A. C. Carniel, “Defining and Designing Spatial Queries: The Role of Spatial Relationships,” *Geo-spatial Information Science*, vol. 27, no. 6, pp. 1868–1892, 2024.

**[29]** X. Zhang and A. Eldawy, “Spatial Query Optimization with Learning,” *Proceedings of the VLDB Endowment*, vol. 17, no. 12, 2024.

**[30]** A. Abdullah, S. Daruki, and J. M. Phillips, “Range Counting Coresets for Uncertain Data,” in *Proceedings of the 29th Annual ACM Symposium on Computational Geometry (SoCG)*, 2013.

**[31]** N. Dalvi and D. Suciu, “Management of Probabilistic Data: Foundations and Challenges,” in *Proceedings of the 26th ACM SIGMOD-SIGACT-SIGART Symposium on Principles of Database Systems (PODS)*, 2007.