---
name: doodlebug
description: Show the user images and get back what they drew and wrote on them. Use when you have made or captured something visual (a screenshot, render, chart, mockup, or several options) and need the user's judgement, or when the user says something looks wrong and pointing at it would be quicker than describing it. Needs Rex.
---

# doodlebug

`doodlebug ask` opens images in a pane beside yours. The user clicks or draws around what they mean, types notes, picks one if there are several, and sends it. The command waits, then prints what they marked.

```sh
doodlebug ask -q "Is the spacing right?" screen.png
doodlebug ask -q "Which layout do you prefer?" a.png b.png c.png
```

- **It waits for a person**, which can take minutes. Run it in the background if your tool allows, or with the longest timeout you have.
- **Ask one clear question** with `-q`. Show at most four images, and name the files so the user can tell them apart, because the names are shown.
- **Images only.** For a web page or an app, take a screenshot first. For the iOS simulator: `xcrun simctl io booted screenshot screen.png`.
- **Look at the pictures it names** before you act. The marked copy shows every mark in place. A close-up shows one marked thing at full size, so you can see exactly which button or line is meant.
- A box around a button or a line of text usually fits it exactly, because a click marks the whole thing.
- Positions are in the original image's pixels, and the numbers match the marked copy. `review.json`, next to the marked copy, has the same as data.
- "Overall: Looks good." means they pressed *Looks good* without marking anything. "Sent back with no marks and no comment" is not approval. Ask if it matters.
- If it says that parts were covered, the user hid them on purpose. Work from the covered copy, and don't look for the original.
- Exit status 3 means they closed it without answering. Don't open it again unless they ask.
