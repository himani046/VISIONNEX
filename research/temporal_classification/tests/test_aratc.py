import pandas as pd
from research.temporal_classification.aratc import classify_track, transition_rate

def test_local_agreement_prefers_temporally_supported_class():
    g = pd.DataFrame({
        "frame": [0,1,2,3,4],
        "class_name": ["Sedan","Sedan","SUV","Sedan","Sedan"],
        "confidence": [.8,.8,.99,.8,.8],
    })
    label, scores = classify_track(g, gamma=1, beta=2, radius=1)
    assert label == "Sedan"
    assert '"Sedan"' in scores

def test_transition_rate():
    g = pd.DataFrame({
        "job_id": ["j"]*4, "object_type": ["vehicle"]*4,
        "track_id": [1]*4, "frame": [0,1,2,3],
        "pred": ["car","car","truck","car"]
    })
    assert transition_rate(g, "pred") == 2/3
