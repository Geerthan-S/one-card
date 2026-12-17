# Real data sources for One Card

Checked 16 Dec 2026, late evening IST, from the cloud. Licences were read on each dataset's own page unless marked otherwise. Only real people's text counts as real. Generated rows (`data/generated/`) and annotator-written rows are never counted as real.

**Short version.** Openly licensed, real citizen-complaint text in Indian languages is very scarce. Apart from Hindi (possibly some tweets inside the Mac's tweet sets, counted when the loader runs) and Bengali (BanglaPSG, from Bangladesh), nothing usable was found for Marathi, Gujarati, Urdu, Odia, Malayalam, Telugu, Kannada or Tamil. Those languages will be scored only on the generated rows, and the README should say so.

The cloud cannot reach Mendeley, Zenodo, Kaggle, OpenCity or Hugging Face downloads, so every file below is downloaded on the Mac.

## Kept

| Source | Link | Licence | Languages | Rows | Real? | Fit for routing | Where |
|---|---|---|---|---|---|---|---|
| Janaagraha I Change My City complaints log 2019-2022 (OpenCity) | https://data.opencity.in/dataset/i-change-my-city-data | **Not shown on the dataset page.** Earlier notes say CC BY-SA 2.0 from a web search. Ask OpenCity or keep the "unconfirmed" note in the README. | English (Bengaluru) | about 15,000 after cleaning | Yes, citizen complaints with ward and type | High: has department types | Mac, inside `data/corpus.jsonl` |
| Social media related transit reviews (Mendeley h96wg5h3x7 v2) | https://doi.org/10.17632/h96wg5h3x7.2 | CC BY 4.0 | Mostly English; Hindi share unknown until the loader runs | about 11,000 tweets | Yes, tweets to @RailMinIndia | Railways | Mac |
| Citizen Centric Complaints and Grievances on Twitter (Mendeley w2cp7h53s5 v1) | https://doi.org/10.17632/w2cp7h53s5.1 | CC BY 4.0 | Mostly English; Hindi share unknown until the loader runs | in the Mac's 34,834 | Yes, tweets to four government accounts, marked complaint or not | Complaint vs not; no department | Mac |
| Killer Road Complaint Tweets (Mendeley dm6s252524 v1) | https://doi.org/10.17632/dm6s252524.1 | CC BY 4.0 | English | in the Mac's 34,834 | Yes | Roads | Mac |
| Indian Railways complaint tweets (faizmubeen, Hugging Face) | https://huggingface.co/datasets/faizmubeen/indian_railways_complaint_tweets | MIT (stated by the uploader; how the tweets were collected is not documented) | English | 4,535 | Real tweets, by the look of them | Railways, complaint or not | Mac |
| Indian transport grievance tweets (Pullanikkat et al. 2024, SNAM) | https://github.com/sohampoddar26/indian-transport-snam | GPL-3.0 (share-alike; licence copy in `data/real/snam_transport/LICENSE`) | 647 English, 1 typed Hindi | 648 after cleaning | Yes | Transport, railways, police | **In this repo**: `data/real/snam_transport/snam_transport.csv` |
| BanglaPSG: Bangla Public Service Grievance Dataset (Mendeley kcr8zfmtvb v1, 11 Mar 2026, Md Mijanur Rahman) | https://doi.org/10.17632/kcr8zfmtvb.1 | CC BY 4.0 | Bengali | not stated on the page | Yes: public posts and comments from Facebook, YouTube, Reddit, Instagram | Six categories (food, road and transport, water, waste, electricity, healthcare) and three severity levels | Download on the Mac; entry `bangla_psg` in `data/real/sources.json` is off until its columns are filled. **From Bangladesh, not India**: say so in the README. |
| Geerthan's 25,000-row search result | on the Mac | unknown until inspected | unknown | about 25,000 | unknown | unknown | Entry `mac_search_25k`, off until `--inspect` shows the columns and the dataset page gives licence and origin |

## Not used

| Source | Link | Why not |
|---|---|---|
| NeuralSpace citizen_nlu (283,015 rows in nine Indian languages, already in the Mac's corpus) | https://huggingface.co/datasets/neuralspace/citizen_nlu | **CC BY-NC-SA 4.0: non-commercial only, share-alike.** Also written by annotators, not real messages. The loader never counts these as real. If they are shown at all, label them "annotator-written, non-commercial licence". |
| Bilingual civic complaint dataset, English and Marathi (IEEE DataPort, Oct 2026) | https://ieee-dataport.org/documents/bilingual-civic-complaint-classification-dataset-english-and-marathi-public-service | Needs an IEEE DataPort subscription. 304 Marathi rows, but the page does not say if they are real or translated. |
| L3Cube MahaSent and other L3Cube Marathi sets | https://github.com/l3cube-pune/MarathiNLP | CC BY-NC-SA 4.0 (non-commercial). Real Marathi tweets, but mostly political, not complaints. |
| kunalpro379/grivances (Hugging Face) | https://huggingface.co/datasets/kunalpro379/grivances | No licence stated; rows look generated (templated). |
| Hindi product-review complaints (ICON 2020) | https://aclanthology.org/2020.icon-main.14 | No public release found; product reviews, not civic. |
| Vaani (IISc/ARTPARK) and IndicVoices speech transcripts | https://huggingface.co/datasets/ARTPARK-IISc/Vaani-transcription-part | Sign-in and agreement needed to access; speech, not complaints. Skipped. |
| BBMP Sahaaya grievances | https://github.com/Vonter/bbmp-citizen-grievances | No citizen complaint text, only categories and staff remarks. |

## Per language (top 10)

| Language | Real rows found | Source |
|---|---|---|
| Hindi | 1 so far (SNAM, typed in English letters); maybe more inside the Mendeley tweet sets, counted when the loader runs on the Mac | |
| Bengali | BanglaPSG, count after download | Bangladesh |
| Marathi | nothing found | |
| Telugu | nothing found | |
| Tamil | nothing found | |
| Gujarati | nothing found | |
| Urdu | nothing found | |
| Kannada | nothing found | |
| Odia | nothing found | |
| Malayalam | nothing found | |

Ideas that were not checked tonight and may be worth one look if time allows: state grievance portals' open data on data.gov.in (most publish only counts, not text), and Mozilla Common Voice sentence lists (open, but not complaints).
