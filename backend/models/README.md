# PPE detection model

This application does **not** ship a YOLO weight file.

A standard Ultralytics YOLO model trained on COCO (`yolov8n.pt`, `yolo11n.pt`, etc.)
detects everyday objects such as `person`, `car`, and `dog`. It typically **does not**
include PPE classes such as helmet, hard hat, or safety vest.

## What to put here

1. Train or obtain a YOLO model whose class list includes the PPE you care about
   (for example `helmet`, `vest`, `person`).
2. Save the weight file as `ppe.pt` in this folder, **or**
3. Point Settings → Model path at the `.pt` file on disk.

## How the app checks the model

On startup and on the Settings page the API loads the configured file (when present)
and lists `model.names`. Safety rules only run automatically when an alias matches
one of those class names. If a rule’s classes are missing, findings are marked
`needs_review` instead of inventing detections.

## Class aliases

If your model uses different labels (`hardhat` instead of `helmet`), edit the rule
aliases in Settings so they match `model.names` exactly (matching is case-insensitive
and treats hyphens like underscores).
