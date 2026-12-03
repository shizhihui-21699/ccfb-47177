# -*- coding: utf-8 -*-
"""拼版折手系统：折页几何引擎、帖规划、版面布局与工艺参数。"""

from .fold import impose_signature, build_fold_plan
from .planner import plan_signatures, ImpositionPlan, SignaturePlan
from .layout import fit_sheet, SheetLayout
from .params import (TRIM_SIZES, PRESS_SHEETS, PAPER_THICKNESS, BINDINGS,
                     FOLD_METHODS, PRESS_MARGINS, paper_thickness, max_folds)

__all__ = [
    "impose_signature", "build_fold_plan", "plan_signatures",
    "ImpositionPlan", "SignaturePlan", "fit_sheet", "SheetLayout",
    "TRIM_SIZES", "PRESS_SHEETS", "PAPER_THICKNESS", "BINDINGS",
    "FOLD_METHODS", "PRESS_MARGINS", "paper_thickness", "max_folds",
]
