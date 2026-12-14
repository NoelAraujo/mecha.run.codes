/-!
Model of `compute_score` (src/rcc/engine/grading.py): the grade is
`10 * correctWeight / totalWeight`. The properties are stated on the integer
numerator and denominator, so no rounding is involved. Floating point and the
database's two-decimal column are outside this model.
-/

structure Case where
  weight : Nat
  ok : Bool

def total : List Case → Nat
  | [] => 0
  | c :: rest => c.weight + total rest

def correct : List Case → Nat
  | [] => 0
  | c :: rest => (if c.ok then c.weight else 0) + correct rest

/-- The grade stays between 0 and 10 (naturals give the lower bound). -/
theorem correct_le_total (cs : List Case) : correct cs ≤ total cs := by
  induction cs with
  | nil => simp [correct, total]
  | cons c rest ih =>
    simp only [correct, total]
    split <;> omega

/-- Fixing a wrong case never lowers the grade (the total is unchanged). -/
theorem fixing_a_case_never_lowers (before after : List Case) (w : Nat) :
    correct (before ++ ⟨w, false⟩ :: after) ≤ correct (before ++ ⟨w, true⟩ :: after)
    ∧ total (before ++ ⟨w, false⟩ :: after) = total (before ++ ⟨w, true⟩ :: after) := by
  induction before with
  | nil => simp [correct, total]
  | cons c rest ih =>
    simp only [List.cons_append, correct, total]
    omega

/-- Getting every case that is worth something right gives exactly 10, even if
zero-weight cases fail. (With a total of zero the code defines the grade as 0.) -/
theorem all_weighted_correct_is_full (cs : List Case)
    (h : ∀ c ∈ cs, c.weight ≠ 0 → c.ok = true) :
    correct cs = total cs := by
  induction cs with
  | nil => rfl
  | cons c rest ih =>
    have tail := ih (fun x hx => h x (by simp [hx]))
    simp only [correct, total, tail]
    cases hok : c.ok
    · have zero : c.weight = 0 := by
        cases hw : c.weight with
        | zero => rfl
        | succ n =>
          have := h c (by simp) (by omega)
          simp [hok] at this
      simp [zero]
    · simp
