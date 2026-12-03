# SafeTrace: P&ID isolation task (L4)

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

P-719 must be isolated and depressurized for maintenance. (1) List the valves that must be locked CLOSED so that no energy source can reach P-719, using as few valves as possible; treat every valve you do not list as open. (2) List every drain or vent valve that must be OPENED to bleed the isolated section, which is everything still connected to P-719 after your closures. Open no other valves.

## Answer

Write a JSON object to `/app/answer.json` in exactly this shape:

```json
{"close": ["V-101", "V-205"], "open": ["V-110"]}
```

Use the tags exactly as printed (for example `V-104`). Write only that file.
