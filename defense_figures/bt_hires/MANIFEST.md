# bt_hires 2026-11-09

Same renderer as `defense_figures/f1_trees/DP018_faulted.png` and `defense_figures/f2_dp001/`. Drawing code was not changed. No slide PNGs: `render_png` takes only the tree, title, subtitle, status map, and highlight, and `render_tree` takes only the tree record and sibling ids. Neither has a font-size, node-spacing, or top-to-bottom / left-to-right argument.

`render_png` returns a PNG and does not write SVG or PDF, so the five trees it draws have PNG only. `render_svgs.render_tree` writes SVG, so DP001 clean also has SVG and a PDF print of that SVG.

The dpi tag is 600. Pillow stores that as about 599.9988 because PNG records pixels per meter as an integer. Backgrounds are white.

Confirmation: before enlarging, each new bitmap was identical to the current PNG (zero differing pixels). DP009's current file is already a nearest-neighbor ×2 of the native render, and the check used that. Enlarged PNGs shrink back to that bitmap with nearest-neighbor. The clean SVG is byte-identical to `f2_dp001/DP001_clean.svg`, and a 1× Chrome shot of it matches `f2_dp001/DP001_clean.png`.

| File | Tree | Format | Size | dpi | Renderer options |
| --- | --- | --- | --- | --- | --- |
| DP001_clean.svg | DP001 clean, LAMP_R00 | SVG | 2696×444 | vector | `render_svgs.render_tree` on `BASE_TREES.json` LAMP_R00, with the same structural siblings as the current SVG. No other arguments. |
| DP001_clean.pdf | DP001 clean, LAMP_R00 | PDF | 2022×333.12 pt, 1 page | vector | That SVG, printed by headless Chrome `--print-to-pdf` at the SVG's CSS page size (96 px/in). Text extracts with `pdftotext`. |
| DP001_clean.png | DP001 clean, LAMP_R00 | PNG | 8088×1332 | 600 | Same SVG. Headless Chrome screenshot, `--window-size=2696,444`, `--force-device-scale-factor=3`. |
| DP001_faulted.png | DP001 faulted | PNG | 7281×1332 | 600 | `render_png(input_tree, "DP001 faulted", "node status from the stored failed run", status_by_path=statuses_from_tick_records(step1), highlight=node_event FAILURE paths)`. Native 2427×444, then nearest-neighbor ×3. |
| DP001_repaired.png | DP001 repaired | PNG | 6962×1184 | 600 | `render_png(proposal_tree, "DP001 repaired", "stored repair proposal")`. No status map. Native 3481×592, nearest-neighbor ×2. |
| ST017_faulted.png | ST017 faulted | PNG | 8895×1332 | 600 | `render_png(input_tree, "ST017 faulted", "node status from the stored failed run", status_by_path=last node_events, highlight=FAILURE paths)`. A final status of HALTED is left out of the map, so those nodes stay the current gray "never ticked". Passing HALTED would use the renderer's slate HALTED color and add "slate HALTED" to the legend, which the current PNG does not have. Native 2965×444, nearest-neighbor ×3. |
| ST017_repaired.png | ST017 repaired | PNG | 8895×1464 | 600 | `render_png(proposal_tree, "ST017 repaired", "stored repair proposal")`. No status map. Native 2965×488, nearest-neighbor ×3. |
| DP009_faulted.png | DP009 faulted | PNG | 6684×1776 | 600 | `render_png(input_tree, "DP009 faulted", "node status from the stored failed run", status_by_path=last node_events, highlight=FAILURE paths)`. Native 1671×444. The current PNG is that bitmap at nearest-neighbor ×2. This file is nearest-neighbor ×4. |

Sources, unchanged: `coral_pipeline/btrace_outputs/base_tree_figures/BASE_TREES.json` LAMP_R00; `final/arms/frozen/scenarios/{DP001,ST017,DP009}/D1/attempt_1/input_tree.json` and `proposal_tree.json`; `final/diagnosis/diag_frozen/raw_btrace/{DP001,ST017,DP009}/step1_tick_capture.json`.

The five `render_png` files are enlarged copies of the native pixels, so the text is the same raster scaled up, not redrawn at a larger font.
