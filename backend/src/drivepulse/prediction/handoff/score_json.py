"""Score JSON snapshots. No automatic feature generation or state reset."""
import argparse,json
from pathlib import Path
from inference.score_snapshots import load_scorer,new_replay_state,score_snapshots
from inference.runtime import CooldownState
p=argparse.ArgumentParser();p.add_argument('snapshots',type=Path)
p.add_argument('--state',type=Path);p.add_argument('--cold-start-date')
a=p.parse_args()
if a.state and a.cold_start_date:p.error('Choose persisted state OR an explicitly intended cold start')
scorer=load_scorer();state=CooldownState.from_dict(json.loads(a.state.read_text()))if a.state else new_replay_state(a.cold_start_date,scorer)if a.cold_start_date else None
def reject_constant(value):raise ValueError('Invalid JSON numeric constant: '+value)
result=score_snapshots(json.loads(a.snapshots.read_text(),parse_constant=reject_constant),state,scorer)
print(json.dumps({'predictions':result,'next_cooldown_state':state.to_dict()if state else None},indent=2,allow_nan=False))
