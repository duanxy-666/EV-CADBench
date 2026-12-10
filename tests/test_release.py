"""Project-level regression checks, including actual geometry mutation tests."""
from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from evcadbench import ROOT, get_task, validate_catalog
from evcad import advanced, engineering


def minimal_cad_candidate(task):
    """Build a synthetic test fixture in memory, never distributed as production CAD gold."""
    spec = task["input"]["engineering_conditions"]
    L, W, H = (spec["envelope_mm"][axis] for axis in ("x", "y", "z"))
    if task["target"]=="2d":
        def outline(x0,y0,x1,y1):
            return {"type":"polyline",
                    "points":[[x0,y0],[x1,y0],[x1,y1],[x0,y1]],"closed":True}
        views={
            "top":[outline(-L/2,-W/2,L/2,W/2)],
            "front":[outline(-L/2,0,L/2,H)],
            "right":[outline(-W/2,0,W/2,H)]
        }
        for port in spec["interface_features"]:
            x,y,z=port["center_mm"]
            if port["axis"]==[0,0,1]:
                view,center="top",[x,y]
            elif port["axis"]==[0,1,0]:
                view,center="front",[x,z]
            else:
                view,center="right",[y,z]
            views[view].append({
                "type":"circle","center":center,
                "radius":port["nominal_diameter_mm"]/2
            })
        return {"schema_version":"evcad-3.0","target":"2d",
                "task_type":task["task_type"],"units":"mm",
                "views":views,
                "annotations":[{"key":f"envelope_{axis}_mm","value":value}
                               for axis,value in spec["envelope_mm"].items()],
                "unknowns":[]}
    features=[{"id":"base","op":"extrude_polygon","params":{
        "points":[[-L/2,-W/2],[L/2,-W/2],[L/2,W/2],[-L/2,W/2]],
        "height":H,"z0":0
    }}]
    for n,port in enumerate(spec["interface_features"]):
        x,y,z=port["center_mm"]
        axis=port["axis"]
        if axis==[0,0,1]: start,length=[x,y,-2],H+4
        elif axis==[0,1,0]: start,length=[x,-W/2-2,z],W+4
        else: start,length=[-L/2-2,y,z],L+4
        features.append({
            "id":f"bore_{n}","op":"cut_cylinder",
            "params":{"radius":port["nominal_diameter_mm"]/2,
                      "height":length,"origin":start,"axis":axis}
        })
    ko=spec["keepout_box_mm"]
    features.append({
        "id":"keepout","op":"cut_box",
        "params":{"size":ko["size_mm"],"center":ko["center_mm"]}
    })
    return {"schema_version":"evcad-3.0","target":"3d",
            "task_type":task["task_type"],"units":"mm",
            "parts":[{"id":"test_fixture","features":features,
                      "pose":{"translation":[0,0,0],"rotation_deg_xyz":[0,0,0]}}],
            "joints":[],"unknowns":[]}


class ReleaseTests(unittest.TestCase):
    def test_catalog_is_exactly_192_actual_question_files(self):
        result=validate_catalog()
        self.assertEqual(result["authored_question_files"],192)
        self.assertEqual(result["task_modes"],
                         {"F-2D":48,"F-3D":48,"R-2D":48,"R-3D":48})

    def test_complete_input_not_falsely_claimed(self):
        for file in (ROOT/"questions").glob("U*/*.json"):
            question=json.loads(file.read_text(encoding="utf-8"))
            self.assertFalse(question["assessment"]["grading_ready"])
            self.assertIsNone(question["assessment"]["formal_benchmark_pass"])
            if question["task_type"].startswith("R-"):
                self.assertEqual(question["input"]["photos"],[])
            else:
                self.assertTrue(question["input"]["engineering_conditions"])

    def test_2d_dxf_and_measured_interfaces(self):
        task=get_task("U01-06-F2D")
        candidate=minimal_cad_candidate(task)
        advanced.validate(candidate,"2d")
        report=engineering.evaluate(candidate,task)
        self.assertTrue(report["engineering_checks_pass"],report)
        self.assertIsNone(report["official_benchmark_pass"])

        mutant=copy.deepcopy(candidate)
        mutant["views"]["top"] = mutant["views"]["top"][:1]
        bad=engineering.evaluate(mutant,task)
        self.assertFalse(bad["engineering_checks_pass"])
        self.assertTrue(any(x["name"].startswith("interface_") and not x["passed"]
                            for x in bad["checks"]))

    def test_3d_real_brep_and_missing_hole_mutation(self):
        task=get_task("U01-06-F3D")
        candidate=minimal_cad_candidate(task)
        advanced.validate(candidate,"3d")
        report=engineering.evaluate(candidate,task)
        self.assertTrue(report["engineering_checks_pass"],report)
        self.assertIsNone(report["official_benchmark_score"])

        mutant=copy.deepcopy(candidate)
        mutant["parts"][0]["features"].pop(1)
        bad=engineering.evaluate(mutant,task)
        self.assertFalse(bad["engineering_checks_pass"])
        self.assertTrue(any(x["name"].startswith("interface_") and not x["passed"]
                            for x in bad["checks"]))

    def test_all_forward_engineering_requirements_have_a_feasible_geometry(self):
        # Detect contradictory hole locations, envelopes, and keep-out zones early.
        for qpath in sorted((ROOT/"questions").glob("U*/*.json")):
            if not qpath.stem.endswith(("F2D","F3D")):
                continue
            question=json.loads(qpath.read_text(encoding="utf-8"))
            with self.subTest(task=question["id"]):
                model=minimal_cad_candidate(question)
                result=engineering.evaluate(model,question)
                self.assertTrue(result["engineering_checks_pass"],
                                [x for x in result["checks"] if not x["passed"]])

    def test_R_tasks_are_not_graded_without_real_photos(self):
        q=get_task("U01-06-R3D")
        self.assertIsNone(q["input"]["engineering_conditions"])
        with self.assertRaisesRegex(ValueError,"require verified"):
            engineering.evaluate(minimal_cad_candidate(get_task("U01-06-F3D")),q)


if __name__=="__main__":
    unittest.main()
