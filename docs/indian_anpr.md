# Indian number plate recognition in VISIONNEX (optional)

This adapter runs the public [subash9940/indian-number-plate-recognition](https://github.com/subash9940/indian-number-plate-recognition) command line implementation against an **already uploaded and completed** VISIONNEX video job. It uses a YOLO plate detector, independent ByteTrack plate tracks, and an Indian-plate-specific fine-tuned TrOCR reader. It does **not** replace DAMO-YOLO-L, YOLO26x, the main ByteTrack streams, Kaggle processing or the existing playable camera feed.

## Install

From the VISIONNEX repository root, in the *same Python environment* as the FastAPI service:

~~~bash
python -m pip install -r backend/requirements-anpr.txt
git clone https://github.com/subash9940/indian-number-plate-recognition.git third_party/indian-number-plate-recognition
~~~

Install the correct PyTorch/torchvision CUDA or CPU build first, as described in the backend setup. Configure an authenticated Hugging Face session if the model repository requires one. The upstream script downloads its weights at first run from [subash1652007/indian-plate-ocr](https://huggingface.co/subash1652007/indian-plate-ocr), or you can supply a local directory with **yolo_best.pt** and **trocr_plate/**.

Optional backend/.env values:

~~~dotenv
VISIONNEX_ANPR_SCRIPT=./third_party/indian-number-plate-recognition/anpr.py
VISIONNEX_ANPR_WEIGHTS_DIR=
VISIONNEX_ANPR_OCR_EVERY=5
VISIONNEX_ANPR_TIMEOUT_SEC=7200
~~~

Restart FastAPI. The adapter does not add ANPR packages to the normal backend dependency list. If the optional packages or script are missing, the ANPR job fails with an explanatory error, while existing video jobs and playback continue working.

## Run on footage

1. Upload a video to a registered VISIONNEX camera using the existing local or Kaggle workflow. Wait for the main video job to become **completed**.
2. Select that job in **Observed objects**, then click **RUN INDIAN ANPR** in the Indian plate recognition section.
3. The new FastAPI endpoint runs the upstream script on the **original uploaded video** (the original must remain on the API host). The process writes optional results to data/anpr, separate from the normal annotated video. The ANPR tables are in the existing SQLite file.
4. After processing, inspect the plate reads, votes, confidence and format flag. Search a **complete plate text** to see candidate matches from other camera jobs.

Equivalent REST calls:

~~~bash
curl -X POST http://localhost:8000/api/v1/anpr/jobs/JOB_ID/run
curl http://localhost:8000/api/v1/anpr/jobs/JOB_ID
curl 'http://localhost:8000/api/v1/anpr/plates?plate_text=TN09AB1234'
~~~

Each OCR observation stores its local plate track ID, text, format check, number of voting reads and confidence. An exact same-text match across two recorded camera jobs is **only an unverified candidate match**. Upstream CSV does not include first/last frame times; the adapter does **not** invent timestamps, infer a route or claim verified cross-camera identification. The usual detection IDs are also video-local.

## Performance, licensing and privacy

The upstream author reports **67% exact-match OCR accuracy on 190 held-out plate crops**, not a measured full-video or cross-camera accuracy. Camera view, plate resolution, motion blur, two-line plates, false-positive reads and duplicate tracks can severely affect results. Validate manually against authorized, independently labelled Indian footage. For a defensible cross-camera demo, use fictional plates or authorized staged vehicles with known ground truth and compare exact reads against the labels.

The upstream project's **code is AGPL-3.0**. The model repository describes the TrOCR checkpoint as **non-commercial research/educational only**, with dataset-related restrictions; verify upstream terms before any redistribution or deployment. Upstream source code and weights are not copied into this Git repository. Preserve appropriate notices and comply with the licenses of all models and datasets. License plates can indirectly identify people: restrict access, retain data minimally, and use footage you are allowed to process. The current VISIONNEX prototype does not yet implement production authentication and access controls, so do not deploy this endpoint on a public server.
