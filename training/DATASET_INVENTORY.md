# VISIONNEX Dataset Inventory and Acquisition Gate

**Purpose:** A verified, module-wise dataset register mapped to the approved VISIONNEX synopsis. This is an acquisition and validation plan, not a claim that all listed data has been downloaded or approved for training.

**Review date:** 14 December 2026

## Executive decision

The current vehicle dataset shortlist is a good foundation for Indian vehicle detection and a separate Re-ID benchmark, but it does not cover all synopsis modules. The recommended first dataset set is:

1. **UVH-26** — primary Indian CCTV vehicle detection.
2. **IDD Detection / IDD-2WD / IDD-CRS** — supplementary Indian road-scene, two-wheeler and critical-road-scenario data; select releases based on task and download size.
3. **CityFlowV2 / AI City Challenge 2022 Track 1** — multi-camera tracking benchmark.
4. **VeRi-776** — vehicle Re-ID benchmark, subject to its non-commercial access process.
5. **CrowdHuman** — person detection under occlusion.
6. **JHU-CROWD++** — crowd counting/density research benchmark.
7. **Indian number-plate data** — candidate sources below; none should be treated as approved OCR training data until text labels and terms are inspected.
8. **Event video** — no single event dataset is approved as a direct substitute for VISIONNEX event labels. Build a carefully scoped, event-specific evaluation set from authorized recordings and use public anomaly datasets only for exploratory baselines.

## Module-wise inventory

### A. Traffic intelligence — vehicle detection, tracking, flow and congestion

| Dataset | Verified description | Role | Limitations / decision |
|---|---|---|---|
| [UVH-26 — IISc / Hugging Face](https://huggingface.co/datasets/iisc-aim/UVH-26) | 26,646 high-resolution images from about 2,800 Bengaluru Safe City CCTV cameras; about 1.8M boxes; 14 India-specific vehicle classes; Majority Voting and STAPLE annotation variants. Dataset license reported as CC BY 4.0 by IISc. | **Primary** Indian CCTV detector fine-tuning and held-out Indian detection evaluation. | Image dataset, not a temporally linked multi-camera identity benchmark. Confirm exact split and annotation files in the downloaded release. Attribute and cite the dataset. |
| [IDD Detection / IDD dataset portal](https://indiadrivingdata.org/) | IDD portal lists IDD Detection (10,000 images), IDD-2WD (15,000+ images / 50,000+ instances), IDD-MTSVD and IDD-CRS (500+ hours of critical road-scenario video), among other releases. | Supplementary Indian road domain; IDD-2WD for two-wheeler/rider-focused analysis; IDD-CRS may support temporal scenario work. | Portal requires account/login for downloads and has dataset-specific terms. Do not treat every IDD sub-dataset as one interchangeable annotation set. Choose specific releases and audit labels. |
| [IDD Segmentation details](https://idd.insaan.iiit.ac.in/dataset/details/) | Foundational segmentation release has 10,003 images from 182 Indian drive sequences; 6,993 train, 981 validation and 2,029 test. | Road context, drivable-area and scene understanding, if included in the traffic module. | Front-facing moving-vehicle camera data, not fixed CCTV. Preserve sequence split; don't use it as fixed-camera CCTV validation. |
| [DATS_2022 — Mendeley Data](https://data.mendeley.com/datasets/nfc34n8svj/2) | More than 10,000 Indian-road images; source includes short video sequences sampled at 30 FPS. Only a small subset has annotations in XML, TXT and JSON. CC BY 4.0. | Optional supplementary detection data after annotation audit. | **Do not count all 10,000+ images as labelled.** First quantify labelled images and classes; annotation coverage is limited. |
| [COCO](https://cocodataset.org/) | General-purpose object detection benchmark. | Optional generic pretrained baseline / sanity check. | Not an Indian-traffic replacement; use only if useful for baseline comparison. |

**Decision:** UVH-26 is the first detector dataset. Add only audited IDD/DATS subsets after class mapping and split review. Keep source-specific test sets separate to report domain performance.

### B. Within-camera tracking and cross-camera vehicle Re-ID

| Dataset | Verified description | Role | Limitations / decision |
|---|---|---|---|
| [AI City Challenge dataset access](https://www.aicitychallenge.org/ai-city-challenge-dataset-access/) | Official portal currently lists 2022 Track 1 city-scale multi-camera vehicle tracking among datasets available for download; it also lists 2021 multi-camera vehicle Re-ID. | **Primary multi-camera benchmark** for cross-camera association experiments and evaluation protocol. | Non-Indian traffic domain. Follow exact track readme, camera topology and evaluation split. The portal says datasets not explicitly listed may no longer be accessible. |
| [AI City Challenge 2021 Track 2](https://www.aicitychallenge.org/2021-data-and-evaluation/) | CityFlowV2-ReID includes 85,058 images, 440 training identities and 440 test identities, with 1,103 query images. | Re-ID benchmark / comparison. | Benchmark identities are not Indian identities; do not report Indian-domain accuracy from this alone. |
| [VeRi-776 official project](https://vehiclereid.github.io/VeRi/) | More than 50,000 images of 776 vehicles from 20 cameras; labels include vehicle attributes, plate boxes/text and spatiotemporal context. Access is requested by email for non-commercial research. | Vehicle Re-ID model development and benchmark evaluation. | Access is controlled for non-commercial use. Confirm terms before downloading/sharing. Not an Indian traffic dataset. |
| Indian camera identity-labelled footage | No verified public Indian CCTV vehicle Re-ID dataset approved in this inventory. | Essential for final Indian-domain validation. | Collect only authorized footage with documented camera IDs, time synchronization and consistent vehicle identity annotations. If unavailable, clearly report Indian cross-camera evaluation as a limitation. |

**Decision:** Use CityFlowV2/VeRi to develop and benchmark the method, then validate on an independently annotated Indian multi-camera set. Never merge identity numbers across datasets. A ByteTrack ID remains camera/video-local until an explicit cross-camera association stage links candidate tracks.

### C. Crowd intelligence — people, density and movement

| Dataset | Verified description | Role | Limitations / decision |
|---|---|---|---|
| [CrowdHuman](https://www.crowdhuman.org/) | 15,000 train, 4,370 validation and 5,000 test images; 470K human instances in train/validation; full-body, visible-body and head boxes. | Person detector training/evaluation under heavy occlusion. | Not an Indian CCTV dataset and not a temporal crowd-motion dataset. |
| [JHU-CROWD++](https://www.crowd-counting.com/) | 4,372 images and about 1.51M point annotations; includes diverse weather/illumination and head-level annotations. | Crowd counting/density estimation research benchmark. | Image-based crowd counting; does not provide multi-camera identity tracking or temporal movement labels. Check download terms on source page. |
| Authorized local camera clips | To be collected/annotated only with permission. | Validate person counts, ROI density, movement and camera-specific thresholds in target deployment conditions. | Define annotation protocol and privacy/retention controls before collection. |

**Decision:** CrowdHuman supports person detection; JHU-CROWD++ supports density/counting. Neither alone validates unusual crowd movement or real-time crowd anomaly alerts. Add temporal labels for those events.

### D. ANPR / OCR — Indian registration plates

| Candidate source | Publicly stated information | Role | Limitations / decision |
|---|---|---|---|
| [Indian Number Plate Dataset (IURS-NPDS), Mendeley](https://data.mendeley.com/datasets/sxrnr7hwtk/1) | Dataset page states 19,309 images with number plates annotated in COCO format; published 15 September 2026. | Candidate plate detector training. | License, OCR transcription availability, split design and image provenance must be inspected before adoption. COCO boxes alone do not train character OCR. |
| [DataCluster Indian Number Plates](https://github.com/datacluster-labs/Indian-Number-Plates-Dataset) | Repository states 20,000+ Indian plate images, 700+ urban/rural locations, COCO/YOLO/VOC/TFRecord formats; full dataset requires contacting provider. | Candidate Indian plate detection and potentially OCR if text labels are supplied. | Access may be commercial/permission-based. Obtain written license and verify character-level ground truth before use. |
| [DataCluster Indian Licence Plate Image Dataset](https://github.com/datacluster-labs/Indian-Licence-Plate-Image-Dataset) | Repository states 6,000+ images from 20+ states and detection/classification annotations. | Additional candidate for plate detection. | Full data by request; confirm actual plate transcription labels and licensing. |
| [Indian ANPR OCR corpus — Hugging Face](https://huggingface.co/datasets/thundarstrom/indian-anpr-ocr-corpus) | Dataset card describes 18,537 plate crops and text labels, CC BY 4.0. | Candidate OCR training/evaluation. | Dataset Viewer currently reports the dataset as empty despite the README description. **Do not rely on it until files can actually be downloaded and verified.** |

**Decision:** ANPR requires two independently audited tasks: (1) plate localization bounding boxes, (2) cropped plate image with exact transcription. Reject any OCR source without ground-truth text and a clear usage license. Evaluate exact-string accuracy and normalized edit distance, not detector mAP alone.

### E. Event intelligence — incidents, congestion, configured violations and crowd anomalies

| Candidate source | Role | Limitations / decision |
|---|---|---|
| [UCF-Crime research dataset](https://www.crcv.ucf.edu/projects/real-world/) | Exploratory baseline for broad surveillance anomaly detection. | Broad anomaly labels are not equivalent to VISIONNEX's operational event taxonomy. Verify access terms and event-level timestamps before using. |
| [FS-UCF-Crime extension](https://data.niaid.nih.gov/resources?id=zenodo_21336650) | A 2026 temporally annotated extension described as fully supervised online video anomaly detection. | Newly published; inspect exact files, annotation protocol, license and event taxonomy. Treat as candidate only. |
| Authorized, event-labelled camera clips | **Required** for target-specific validation of congestion, crowd thresholds, accidents or configured violations. | Create event definitions, start/end times, camera IDs, severity and evidence intervals. Avoid claims of accident/suspicious-activity recognition without suitable labels. |

**Decision:** Begin with transparent rules over vehicle tracks, traffic counts, queue length and crowd density. Train a learned event model only when enough licensed, representative, temporally annotated clips exist for each event class.

### F. Intelligent video search and evidence retrieval

There is no single detector dataset that trains this whole module.

Create a VISIONNEX retrieval benchmark from authorized clips with ground-truth records:
- camera ID and geo-location;
- clip start/end timestamps;
- object class and track/candidate ID;
- optional verified plate text;
- event label and event time interval;
- query text/filters and the relevant clip IDs.

Evaluate Precision@K, Recall@K, retrieval latency, timestamp accuracy and correct-camera rate. For evidence handling, store source provenance and integrity hashes; a search result is a pointer to evidence, not proof of identity or guilt.

## Acquisition priority and gates

| Priority | Action | Gate before accepting data |
|---|---|---|
| P0 | UVH-26 | Download, verify CC BY 4.0 attribution, inspect both consensus annotation variants, class list and split. |
| P0 | IDD Detection / IDD-2WD | Create account, read release-specific terms, download selected release, audit class and sequence splits. |
| P0 | AI City 2022 Track 1 | Confirm access to official release, read track protocol and retain camera/identity metadata. |
| P1 | VeRi-776 | Request non-commercial access and record approval/terms. |
| P1 | CrowdHuman + JHU-CROWD++ | Verify current download and license/terms; convert annotations without dropping ignore/occlusion flags. |
| P1 | Indian ANPR candidate | Obtain actual sample files, character labels and written license; reject if only boxes are available for OCR. |
| P1 | Event candidate videos | Verify event labels, temporal boundaries, source terms and target-event relevance. |
| P2 | Indian multi-camera evaluation set | Obtain authorization, anonymize where appropriate, define retention, annotate identities/camera topology and hold out cameras/sequences. |
| P2 | Retrieval query set | Define queries and relevant clip ground truth; evaluate retrieval separately from model detection. |

## Data integrity and split rules

1. Preserve raw downloads unchanged and record source URL, version, retrieval date, license and checksum.
2. Store processed copies separately; every conversion script must be reproducible.
3. Never randomly split near-duplicate frames from one sequence across train and test. Split by camera, sequence or recording session where possible.
4. Preserve dataset-specific identity namespaces; identity 17 in one dataset is not identity 17 in another.
5. Keep train, validation and test manifests immutable after experiment start.
6. Retain ignore/crowd/occlusion flags when converting annotations.
7. Verify plate OCR transcriptions manually on a sample and check for label leakage.
8. Do not commit raw video, personal data, plate crops, datasets or model weights to GitHub.
9. Record the intended research use and access conditions for each source.
10. Report per-dataset and Indian-domain results separately; never present a foreign benchmark as Indian deployment validation.

## Recommended first experiments

1. Baseline pretrained YOLO detector on a held-out UVH-26 split.
2. Fine-tuned Indian vehicle detector on UVH-26; compare against baseline on the same test set.
3. Evaluate generalization on a separate audited IDD/DATS test set without retraining on that test set.
4. Person detection baseline on CrowdHuman; crowd counting baseline on JHU-CROWD++.
5. Vehicle Re-ID baseline using official VeRi and AI City protocols.
6. Only after the above: Indian multi-camera pilot evaluation, ANPR, and event-specific experiments.

## Source verification references

- IISc UVH-26 announcement: https://www.iisc.ac.in/events/aim-iisc-announces-public-release-of-uvh-26-dataset-and-vision-models-for-indian-urban-traffic/
- UVH-26 dataset card: https://huggingface.co/datasets/iisc-aim/UVH-26
- India Driving Datasets portal: https://indiadrivingdata.org/
- IDD dataset details: https://idd.insaan.iiit.ac.in/dataset/details/
- DATS_2022: https://data.mendeley.com/datasets/nfc34n8svj/2
- AI City dataset access: https://www.aicitychallenge.org/ai-city-challenge-dataset-access/
- AI City 2021 Re-ID protocol: https://www.aicitychallenge.org/2021-data-and-evaluation/
- VeRi official project: https://vehiclereid.github.io/VeRi/
- CrowdHuman: https://www.crowdhuman.org/
- JHU-CROWD++: https://www.crowd-counting.com/
- Indian NPDS: https://data.mendeley.com/datasets/sxrnr7hwtk/1
- UCF-Crime: https://www.crcv.ucf.edu/projects/real-world/

**Status legend:** Verified = source page supports the stated basic description. Candidate = source exists but files/terms/labels still need inspection. Approved = only after local file audit and license review. No dataset in this document is marked downloaded or locally approved.
