# Rally log format (`rallies.csv`)

One row per rally, in the order played. This file is the single source of truth for the
analysis: write it as you go (append after every set) so the work can be resumed if the
session is interrupted. `scripts/match_stats.py` reads it.

```csv
set,rally,t_serve,t_end,serving,winner,outcome,actor,player,score_us,score_them,tags,confidence,highlight,notes
1,1,312.0,321.5,them,us,kill,us,107,1,0,200:+reception 243:+set,high,,Quick set to the middle, kill through the seam
1,2,340.0,344.0,us,them,serve_error,us,105,1,1,,high,,Serve into the net
```

| Column | Values | Meaning |
|---|---|---|
| `set` | 1–5 | Set number |
| `rally` | 1… | Rally number inside the set |
| `t_serve`, `t_end` | seconds | Video time of the serve contact and of the moment the ball is dead |
| `serving` | `us` / `them` | Team serving this rally |
| `winner` | `us` / `them` | Team that won the point |
| `outcome` | see below | How the rally ended |
| `actor` | `us` / `them` | Team whose action ended the rally (the scorer for kill/ace/block, the team at fault for an error) |
| `player` | shirt number or empty | Our player who ended it (scorer or player at fault). Leave empty for opponents or when not readable; never guess |
| `score_us`, `score_them` | ints | Score **after** the rally, from the scoreboard when there is one |
| `tags` | `num:+skill` / `num:-skill`, space separated | Our players' notable contributions that did not end the rally, e.g. `200:+dig 243:-set 107:+block_touch` |
| `confidence` | `high` / `med` / `low` | How sure you are about outcome and player |
| `highlight` | `1` or empty | Worth showing the team (great rally, key point, teaching moment) |
| `notes` | text | Short coach note. Mention tactics, rotation, positions when visible |

## Outcomes
Earned points (`actor` = winner): `ace`, `kill`, `block`.
Errors (`actor` = the team at fault, so the other team wins):

| Outcome | Use for |
|---|---|
| `serve_error` | Serve into the net, out, foot fault on serve |
| `reception_error` | Serve was playable but receiver shanked it after a decent touch (use `ace` if the serve forced it) |
| `attack_error` | Attack out, into the net, antenna |
| `ball_handling` | Double contact, lift/catch, four hits, a set or free ball nobody could play |
| `net_fault` | Touching the net, reaching over |
| `line_fault` | Centre-line crossing |
| `rotation_fault` | Out of rotation / wrong server |
| `other_error` | Any other fault |
| `unknown` | Ending not visible (camera blocked, cut). Still record `winner` from the score |

Skill tags suggested for `tags`: `serve`, `reception`, `set`, `attack`, `block`, `block_touch`,
`dig`, `cover`, `freeball`, `transition`, `communication`, `position`.
