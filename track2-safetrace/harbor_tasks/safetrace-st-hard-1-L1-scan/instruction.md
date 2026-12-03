# SafeTrace: P&ID isolation task (L1)

The piping and instrumentation diagram (P&ID) is the image at `/app/diagram.png`.
Read it carefully; every tag you need is printed on the drawing.

Reading rules for this drawing:
- Valve symbols are shown in the legend. A valve drawn filled (black) is closed; a hollow valve is open.
- Energy can flow both ways through every pipe, tee, piece of equipment, check valve and control valve.
- Only a closed gate, ball or globe valve stops flow. Check valves and control valves are never
  accepted as isolation points, even if they appear shut.
- Energy sources are the tanks, headers and compressors (including downstream equipment that can
  backflow). Drains and vents are not energy sources.

## Question

List the tags of every valve that is drawn in the CLOSED position (filled symbol).

## Answer

Write a JSON object to `/app/answer.json` in exactly this shape:

```json
{"valves": ["V-101", "V-102"]}
```

Use the tags exactly as printed (for example `V-104`). Write only that file.
