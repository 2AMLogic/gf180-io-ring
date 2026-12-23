**Known limitation, measured.** In the model file, every top-level process
section (`typical`, `ff`, `ss`, `fs`, `sf`) loads the *typical* sections
`nfet_06v0_t`, `pfet_06v0_t`, `nfet_06v0_nvt_t` for the 5/6 V devices; only the
3.3 V FETs have skewed sections. So a process corner moves the core devices
but **not the 5 V devices that carry the ring's I/O path**. `klt pdk corners`
also reports `fs` and `sf` as incomplete (MOS skewed, other families left at
typical). The recorded results must say so, and thick-oxide process spread is
covered only by supply, temperature and an explicit margin, not by a corner.
Reference points: the foundry Liberty set spans `ff_n40C_5v50`, `ff_125C_5v50`,
`ss_125C_4v50`, `tt_025C_5v00` `[LIB]`.
