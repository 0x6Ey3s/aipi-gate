# AI models

`scripts/download_models.py` downloads the models and verifies their SHA-256 fingerprint. Only MiniFASNet is stored
here, because it had to be converted.

| File | Source | Licence |
| --- | --- | --- |
| `yunet.onnx` | [OpenCV Zoo, YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) | MIT |
| `sface.onnx` | [OpenCV Zoo, SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface) | Apache 2.0 |
| `nanodet.onnx` | [OpenCV Zoo, NanoDet](https://github.com/opencv/opencv_zoo/tree/main/models/object_detection_nanodet) | Apache 2.0 |
| `face_mask_detection.*` | [AIZOO FaceMaskDetection](https://github.com/AIZOOTech/FaceMaskDetection) | MIT |
| `minifasnet_v2_80x80.onnx` | [Silent-Face-Anti-Spoofing](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing), Minivision | Apache 2.0 |

**Change made to MiniFASNet:** the original file `2.7_80x80_MiniFASNetV2.pth` was converted to ONNX, with a softmax
added at the end. The weights are unchanged. The full licence is in `LICENSE-minifasnet`.
