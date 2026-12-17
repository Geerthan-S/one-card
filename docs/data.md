# Data

Every dataset used, where it came from, its licence, and whether it is real or generated. Back to the [README](../README.md).

## Data used

Counted from the files in this repo and the scripts that pick the rows. Bold rows are text from real people.

| Dataset and source | Real or generated | Licence | Rows / texts used | Used for |
|---|---|---|---|---|
| **Bengaluru complaints, five department types**, [I Change My City 2019-2022](https://data.opencity.in/dataset/i-change-my-city-data) (Janaagraha, via OpenCity) | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **612** (306 to choose the limit, **306 scored**) | **Routing test** |
| **Bengaluru complaints no department handles**, same source | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **551** (275 to choose, 276 scored) | Routing test: hold-back |
| **Original complaints behind the grouping set** (the `en` lines in `eval/grouping.txt`, picked by hand, one house number removed), same source | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **40** (**20** in the scored half) | Grouping test |
| **Unrelated complaints mixed into the grouping test**, same source | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **320** (160 per half) | Grouping test |
| **Complaints averaged into `onecard/common.npy`**, same source | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **320** | Grouping (`new` rule) |
| **Demo complaints** (`scripts/sample_data.py`), same source | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **150** | Demo data |
| **[FLORES-200](https://github.com/facebookresearch/flores)** (Meta AI) sentences, not complaints | **Real people** (human translations) | CC BY-SA 4.0 | **1,240**: 80 each in Bengali, English, Gujarati, Hindi, Kannada, Malayalam, Marathi, Odia, Tamil, Telugu, Urdu; 40 each in Assamese, Kashmiri, Maithili, Manipuri, Nepali, Punjabi, Sanskrit, Santali, Sindhi | Language check |
| [SNAM transport tweets](https://github.com/sohampoddar26/indian-transport-snam) and the other tweet sets listed under [Data](#data) | Real people | See [Data](#data) | 0 in any score or in the demo (648 SNAM tweets are in this repo) | Collected only |
| Translations of the 40 grouping complaints into 7 versions (`eval/grouping.txt`) | Generated (AI) | Made for this project | 280 (140 in the scored half) | Grouping test |
| Very different wordings of 6 problems (`eval/loose.txt`) | Generated (AI) | Made for this project | 36 (**18** in the scored half) | Grouping test |
| Labelled urgency reports (`testset.csv` in the author's earlier prototype, not in this repo). | Generated | Made for this project | 280 (140 to tune, 140 scored) | Urgency test |
| `data/generated/realistic_complaints.csv`. | Generated (AI) | Made for this project | 50 | Separate grouping and routing check |
| Made-up water complaints (`scripts/sample_data.py`) | Generated (AI) | Made for this project | 10 | Demo data |
| Urgency example sentences (`onecard/urgency.py`) | Generated (AI) | Made for this project | 30 | Urgency rating |

The I Change My City complaints come from [data.opencity.in](https://data.opencity.in/dataset/i-change-my-city-data), and are reported as CC BY-SA 2.0; the team has not confirmed this licence on the dataset page.

**Total: 3,143 real texts and 686 generated texts used.** The real ones are 1,903 different real I Change My City Bengaluru complaints and 1,240 translated FLORES-200 sentences, which are not complaints. A text used twice is counted once. Department descriptions are not counted.

**Collected: 34,834 real public complaints, counted before duplicates were removed.** I Change My City 15,253, railway transit 8,473, railway complaints 4,328, IIIT-D 3,610, killer roads 3,170. The `citizen_nlu` set is left out because its licence is non-commercial. Embedding the rest with Param 2 is the next step.

The live site shows about 500 real Bengaluru complaints.

**Past complaints archive.** `scripts/load_archive.py` reads with Param 2: every I Change My City complaint (15,201 after duplicates were removed), then road and IIIT-D tweets that are not marked as non-complaints, do not mention rail, and are at least as close to a city department as the app requires to route a report. That gives 15,584: 15,201 from I Change My City, 336 road tweets and 47 IIIT-D. The archive is searched on the Ask page only, which shows just the 15,201 Bengaluru ones; it is not queued, grouped or mapped. The search runs inside Postgres (pgvector), so only the closest rows leave the database.


## Data

`scripts/build_corpus.py` cleans, masks and de-duplicates the files in `data/raw` (not in this repo). It makes no model call. It keeps 317,849 texts:

- **34,834 real posts**, nearly all in English letters: about 15,000 civic complaints from Bengaluru, with ward and type, and about 19,600 tweets, many of which are not complaints.
- **283,015 requests written by annotators** in nine Indian languages. These are not real citizens' messages, and some sentences read badly.

648 more real transport complaints (647 in English, 1 in Hindi typed in English letters) are in this repo at `data/real/snam_transport/` and are not in the counts above. `scripts/load_real_data.py` combines the real sources listed in `data/real/sources.json`; generated and translated rows are refused there. More real complaints are being added from the Mac.

| Source | Licence |
|---|---|
| Janaagraha, [I Change My City complaints log 2019-2022](https://data.opencity.in/dataset/i-change-my-city-data), via OpenCity | CC BY-SA 2.0 according to a web search, not yet confirmed on the dataset page |
| Meesala and Subramanian, [Social media related transit reviews](https://doi.org/10.17632/h96wg5h3x7.2) | CC BY 4.0 |
| Agarwal, Mittal and Sureka, [Citizen Centric Complaints and Grievances on Twitter](https://doi.org/10.17632/w2cp7h53s5.1) | CC BY 4.0 |
| Agarwal, Mittal and Sureka, [Killer Road Complaint Tweets](https://doi.org/10.17632/dm6s252524.1) | CC BY 4.0 |
| faizmubeen, [Indian Railways complaint tweets](https://huggingface.co/datasets/faizmubeen/indian_railways_complaint_tweets) | MIT, as stated by the uploader |
| Pullanikkat et al. 2024, [Indian transport grievance tweets (SNAM)](https://github.com/sohampoddar26/indian-transport-snam) | GPL-3.0, share-alike; copy in `data/real/snam_transport/LICENSE` |
| NeuralSpace, [citizen_nlu](https://huggingface.co/datasets/neuralspace/citizen_nlu) | CC BY-NC-SA 4.0, non-commercial |

Map: [Leaflet](https://leafletjs.com) 1.9.4 (BSD-2-Clause, in `onecard/static/leaflet`) and CARTO's light basemap, drawn from OpenStreetMap data. City positions in `onecard/cities.csv` are approximate city centres, with district names from the Local Government Directory. Ward positions in `onecard/areas.json` are the middle of the I Change My City complaints in each ward.


## How it was made

The code was written during the build window with an AI coding tool (Claude Code). An earlier prototype by the same author, made before the window, was used as reference for the idea and design.
