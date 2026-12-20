# Wiki pages to publish

These are the GitHub wiki pages (https://github.com/ram290476/starship-game/wiki), kept here because the sessions
that wrote them could read the wiki but not push to it:

* PR #63 (merged Dec 19, 2026): a new `Missions` page, and edits to `Home`, `_Sidebar`, `Simulation-Vision-and-Sites`,
  `Architecture-and-Verification`, `Assets-and-Rendering-Pipeline` and `Local-Setup`.
* Site look PR: a new `Site-Look` page; `Home`, `_Sidebar`, `Simulation-Vision-and-Sites`, `Render-Scenarios` and
  `Assets-and-Rendering-Pipeline` link to it.
* Render scenarios PR: a new `Render-Scenarios` page; `Home`, `_Sidebar`, `Architecture-and-Verification`,
  `Assets-and-Rendering-Pipeline` and `Local-Setup` link to it, and PR #63 is marked merged.

They start from the wiki as of commit `d2e25a1` (Dec 19, 2026). To publish them (from the repo root, on a machine
signed in to GitHub):

```
git clone https://github.com/ram290476/starship-game.wiki.git /tmp/starship-game.wiki
cp docs/wiki/*.md /tmp/starship-game.wiki/ && rm /tmp/starship-game.wiki/README.md
cd /tmp/starship-game.wiki && git add -A && git commit -m "Document missions, render scenarios, the site look and cinematic presets" && git push
```

Once the wiki is updated, this folder can be deleted.
