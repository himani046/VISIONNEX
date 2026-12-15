# DAMO-YOLO vendored source

This directory contains source from [tinyvision/DAMO-YOLO](https://github.com/tinyvision/DAMO-YOLO), pinned to upstream commit `319572eef367340267ab6ab8ae253527a71d7c3a`.

The upstream Apache-2.0 LICENSE and NOTICE are retained. VISIONNEX-specific additions are `configs/uvh26_damoyolo_L.py` (derived from the upstream L45 config for the 14 UVH-26 vehicle classes) and `uvh_classes.txt` (the matching class order). The tracked upstream `tools/demo.py` is patched by `scripts/prepare_damo_yolo.py` at setup time to support native `.pth` checkpoints.
