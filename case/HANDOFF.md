Design a 3D-printable case for my e-ink card display and give me the STL files to download, in a 3D Builds artifact if you can make one.

WHAT IT HOLDS
A Raspberry Pi 3 Model A+ plugged into the back of a Waveshare 3.7" e-Paper HAT (480x280), as one stack. It sits on a desk showing one trading card at a time, in portrait (tall).

ASK ME FIRST
1. Which printer and filament do I have?
2. Standing in portrait, is the display's ribbon cable at the top or the bottom?
3. My caliper measurement of the stack, from the display glass to the lowest point under the Pi.

COORDINATES (mm)
Looking at the display, with the 40-pin header edge at the TOP and the ribbon cable at the LEFT. Origin is the HAT's top-left corner, x right, y down.

FROM THE MAKERS' DRAWINGS
- HAT board: 96.5 x 58.0. Bare panel: 54.9 x 93.3 x 0.78. Visible area: 81.12 x 47.32.
- Pi 3A+ board: 65 x 56, corner radius 3, mounting holes 3.5 in from each edge (58 x 49 apart).
- Connector heights above the Pi board: HDMI 6.5, USB-A 7.0, audio 6, header 8.5.

MEASURED FROM PRODUCT PHOTOS, ABOUT +/-0.5
- Visible area: x 9.8 to 91.4, y 5.4 to 53.0.
- Header centre: x 37.2, y 4.3. The Pi lies behind the HAT.
- Pi board: x 4.7 to 69.7, y 0.8 to 56.8.
- Pi mounting holes: x 8.2 and 66.2, y 4.3 and 53.3.
- Bottom edge (y 56.8), centres: micro-USB power x 15.3, HDMI x 36.7, audio x 58.2.
- Right edge (x 69.7): USB-A centre y 25.3, facing right.
- The ribbon cable folds round the left edge, about y 16 to 42.

ESTIMATES TO CONFIRM BEFORE A FULL PRINT
- Gap between the HAT and Pi boards: about 11.
- Total stack depth: about 18.
- microSD: under the Pi on the left edge, near y 29, sticking out about 2.5.

REQUIREMENTS
- Two parts: a front frame and a back shell. Prefer snap fits, or M2.5 screws if they are more reliable.
- The window shows the whole visible area with about 0.5 to spare. Nothing may press on the glass, and the ribbon cable needs at least 2 of clear space.
- 0.4 clearance around the HAT, walls about 2, no supports if possible.
- Openings: micro-USB power (allow for a plug body about 12 x 8), and microSD if it can be reached. HDMI, audio and USB-A can stay closed.
- Vents near the Pi's processor.
- A stand that leans it back about 15 degrees in portrait, with room for the power plug on the side.
- A clean, original look. No characters or logos from any card game.

CHECK BEFORE HANDING OVER
- Each STL is watertight, in mm, and laid flat for printing.
- The Pi and HAT stack does not touch the case anywhere it should not.
- Also give me a thin test piece (frame outline, window and power opening) to check the fit before the full print.
