---
name: inkback
description: Show the user images and get back what they drew and wrote on them. Use when you have made or captured something visual (a screenshot, render, chart, mockup, or several options) and need the user's judgement, or when the user says something looks wrong and pointing at it would be quicker than describing it. Needs Rex.
---

# inkback

`inkback ask` opens images in a pane beside yours. The user draws on them, types notes and presses Enter. The command waits, then prints what they marked.

```sh
inkback ask -q "Is the spacing right?" screen.png
inkback ask -q "Which layout do you prefer?" a.png b.png c.png
```

- **It waits for a person**, which can take minutes. Run it in the background if your tool allows, or with the longest timeout you have.
- **Ask one clear question** with `-q`. Show at most four images, and name the files so the user can tell them apart, because the names are shown.
- **Images only.** For a web page or an app, take a screenshot first. For the iOS simulator: `xcrun simctl io booted screenshot screen.png`.
- **Open the marked copy** it names before you act. A note such as "too tight" only makes sense with the drawing.
- Positions are in the original image's pixels, and the numbers match the marked copy.
- "Sent back with no marks and no comment" is not approval. Ask if it matters.
- Exit status 3 means they closed it without answering. Don't open it again unless they ask.
