"""Synthetic only: regenerate private pilot interchange examples from scratch."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).parent


def write(name, obj):
    p = ROOT / name
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return hashlib.sha256(p.read_bytes()).hexdigest()


def action(skill, actor, outcome, time, side="us", **extra):
    return dict(skill=skill, actor=actor, outcome=outcome, time=time,
                video_id="synthetic", side=side, visibility="full",
                observation="observed", confidence="high", **extra)


def fixture():
    # Deliberately incomplete score coverage; no real match or player.
    scores = [[25, 2], [25, 0], [25, 0]]
    p = ROOT / "rallies.csv"
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["set", "rally", "video_id", "t_serve", "t_end", "timing_confidence", "serving", "winner"])
        for i in range(1, 8):
            w.writerow([1, i, "synthetic", i*10, i*10+8, "high", "them" if i in (3,6) else "us", "them" if i in (2,5) else "us"])
    rsha = hashlib.sha256(p.read_bytes()).hexdigest()
    m = dict(season="2099-00", nevobo_match_id="999999999", team="Spaarnestad HS 11",
             status="finalized", approved_for_publication=True, official_set_scores=scores,
             videos=[dict(video_id="synthetic", duration_seconds=100)],
             sha256={"rallies.csv":rsha})
    msha = write("manifest.json", m)
    stats = dict(season=m["season"], match_id=m["nevobo_match_id"], expected_rallies=77,
                 logged_rallies=7, inputs={"official_set_scores": scores},
                 source_sha256={"manifest.json":msha,"rallies.csv":rsha},
                 analytical_eligibility=dict(score_flow=True, technical_observations=True, season_rate_aggregation=True))
    sha = write("match.json", stats)
    doc = dict(schema_version="1.0", season=m["season"], match_id=m["nevobo_match_id"],
               team=m["team"], source_sha256={"match.json":sha,"manifest.json":msha,"rallies.csv":rsha},
               participants=[91,92,93,94,95,96,97], participants_complete=False,
               replay_windows=[dict(video_id="synthetic", start=90,end=91)], rallies=[])
    contacts = [
        [action("serve",91,"ace",11,target_zone=5), action("reception",None,"error",12,side="them")],
        [action("serve",91,"error",21)],
        [action("serve",None,"in_play",31,side="them"),action("reception",92,"positive",32),
         action("set",93,"playable",33,set_destination=94),action("attack",94,"kill",34,attack_phase="first")],
        [action("serve",91,"in_play",41),action("attack",None,"continued",42,side="them"),
         action("block",95,"touch",43),action("dig",96,"controlled",44),
         action("set",93,"limited",45),action("attack",94,"kill",46,attack_phase="transition")],
        [action("serve",91,"in_play",51),action("attack",94,"blocked_terminal",55),
         action("block",None,"point",56,side="them")],
        [action("serve",None,None,61,side="them"),action("dig",96,None,62)],
        [],
    ]
    for i, acts in enumerate(contacts,1):
        status = "complete" if i <= 5 else "partial" if i == 6 else "not_reviewed"
        for j,a in enumerate(acts,1): a["contact"]=j
        doc["rallies"].append(dict(set=1,rally=i,review=status,coverage={k:status for k in
                                 ("serve","reception","attack","set","block","dig")},actions=acts,
                                 on_court=dict(players=[91,92,93,94,95,96],video_id="synthetic",time=i*10,
                                               observation="observed",confidence="high") if i <= 5 else None))
    write("actions.json",doc)


if __name__ == "__main__":
    fixture()
