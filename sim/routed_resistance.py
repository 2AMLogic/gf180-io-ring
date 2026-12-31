"""SPICE cards for the extracted metal resistance in the routed pad and rail clamp benches."""

RESISTANCE_CARDS = (
    ".param r_high='rsh_rm4 > 0.095 ? 1 : 0'",
    ".param r_low='rsh_rm4 < 0.085 ? 1 : 0'",
    ".param r_typ='1 - r_high - r_low'",
)

# rm1..rm4 in sm141064.ngspice: r_tc1 = 3.33e-3 about 25 C. Metal5 (tm11k) has 3.7e-3; the
# networks are mostly Metal1-4, so its extra 3 % at 125 C is left out and stated in the README.
TC1, T_NOM = 3.33e-3, 25


def resistor(name, a, b, typical, high, low):
    return (f"R{name} {a} {b} r='(r_typ*{typical:.6g}+r_high*{high:.6g}+r_low*{low:.6g})"
            f"*(1+{TC1}*(temper-{T_NOM}))'")
