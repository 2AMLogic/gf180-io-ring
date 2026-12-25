# What this directory holds besides `record.md`

The run was submitted as three requests (`run.sh --only
esd_cross_domain,esd_cross_domain_noclamp,esd_cross_domain_nojunction`). `esd_cross_domain` completed
on the batch fleet (15 corners). Both controls were refused at launch with `batch_no_capacity` on
every attempt between about 13:25 and 15:20 UTC; each refusal is under `superseded/`.

To finish the record, `requests.list` was narrowed by hand to the completed request and
`origin.sha256` resealed, then `run.sh --resume` collected it (nothing was resubmitted). The list and
digests as submitted, and the two refused requests, are under `superseded/refused-controls/`.

`controls-local/` holds the two negative controls at **ONE corner (typical, 25 C), run locally**
(`klt sim --backend local`, klt 0.10.12.dev16+g9ff9a5764e1a, ngspice-47, models not staged). They are
not a 15-corner result. To run them over the grid:

    sim/gpio-corners/run.sh --only esd_cross_domain_noclamp,esd_cross_domain_nojunction

A second attempt at about 19:33 UTC (all three requests, into a new record, commit `d3277cf`) was
stopped by hand after about 15 minutes. The first request (`esd_cross_domain`) was refused with
`batch_no_capacity` when its 600 s capacity wait ran out; the second was still waiting and the third
was not submitted. It produced no results. The refusal log is under `superseded/second-attempt/`.
