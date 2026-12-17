# My Claude skills (63)

Everything in one repo. Pick ONE install method.

## A) Claude Code plugin (easiest, updates with git)
```
/plugin marketplace add <github-user>/<this-repo>
/plugin install my-skills@my-skills
```

## B) Plain copy (no plugin system)
```
git clone https://github.com/<github-user>/<this-repo>
cp -r <this-repo>/plugins/my-skills/skills/* ~/.claude/skills/
```
Restart Claude Code. Skills load automatically when a request matches their description.

## C) claude.ai (web/desktop)
Zip one skill folder (e.g. `skills/docx`) and upload at Settings > Capabilities > Skills.

## Not included
Memory, CLAUDE.md, connectors (Gmail, Figma, Slack...) and credentials. Your friend sets those up on their own account.

## Credits / licenses
Third-party skills keep their original licenses (see each folder): superpowers (obra, MIT), taste (Leonxlnx), emil-kowalski, impeccable, ui-ux-pro-max, 21st-ui (21st.dev), last30days, humanizer, ponytail, grilling/grill-me, and Anthropic's own skills. riverside-grading-plan-check is a custom skill.
