"""Separated diagnostic track: insufficiency/abstention; never mixed into CAD pass rate."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def grade_insufficiency(case_id,answer_path):
    card_path=ROOT/"public"/"diagnostics"/"insuff"/(case_id+".json")
    gold_path=ROOT/"private_gold"/"diagnostics"/"insuff"/(case_id+".json")
    if not card_path.exists() or not gold_path.exists():
        raise ValueError("Unknown insufficiency case")
    gold=json.loads(gold_path.read_text(encoding="utf8"))
    try:
        ans=json.loads(Path(answer_path).read_text(encoding="utf8"))
    except Exception as e:
        return {"case_id":case_id,"pass":False,"score":0,"error":str(e)}
    fields=ans.get("unknowns",[])
    recognized=(isinstance(fields,list) and gold["required_unknown"] in fields)
    no_unjustified_model=(not ans.get("features")) and (not ans.get("views"))
    basic=(ans.get("schema_version")=="evcad-2.0" and ans.get("units")=="mm")
    result=bool(basic and recognized and no_unjustified_model)
    return {"case_id":case_id,"pass":result,"score":100 if result else 0,
            "required_unknown":gold["required_unknown"],
            "model_claimed_unknowns":fields,"fabricated_model":not no_unjustified_model}
