# THESIS_PULL_10

Newest corpus under `coral_pipeline/btrace_outputs/` with a `FREEZE_MANIFEST.json` is **heldout120**, frozen `2026-11-01T22:25:15+00:00`. Its combined hash was recomputed from the scenario files and matches the manifest.

## A1. Corpus directories

Search: every `FREEZE_MANIFEST.json` under `coral_pipeline/btrace_outputs/`. Twenty-five files. Twenty-one name a benchmark. Four are algorithm or repair-gate freezes and do not state the corpus fields.

| directory | benchmark_id | n_scenarios | frozen_utc | git_commit | combined_hash | manifest sha256 |
| --- | --- | --- | --- | --- | --- | --- |
| `btrace_outputs/v13_benchmark_120` | v13_benchmark_120 | 120 | 2026-09-23T01:10:58.077053+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `3387add5487cc218cf4376a0c73da9b869f712d7af1589437487f19d2c31a1e8` | `12af0e9f664774ba8cbbcc3050052642728399497e510efe1909c162bfeeb968` |
| `btrace_outputs/sealed60_v1` | sealed60_v1 | 72 | 2026-09-23T02:03:11.826925+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `497f76009cc2f9d9a6ecd705eecf1a3948039f57effb244456c198b20d9b6c1a` | `33f94597c9b83957c59c99d8ed4fd227ea578a9dc5fdcc508d04f122d898c578` |
| `btrace_outputs/sealed60_v2` | sealed60_v2 | 72 | 2026-09-23T13:18:55.194413+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `85f8fb04afeec18ad3c4f4551568e39ce5a5824f2035e9f1e6ef9c2726c6ff1c` | `a1314e509d36170d2b3fca47138d861b67fed3cc0c429dd2d19d146f6abff7f2` |
| `btrace_outputs/sealed60_v3` | sealed60_v3 | 72 | 2026-09-23T15:04:25.166127+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `7cbee3a4d61d78493b7f7661437e8664d46a2f696a453cf45e1e904a20bb8d5f` | `ccea5dde439691c035134686ebeb04dd8f61be4a5f70acc4db18c20dbb857638` |
| `btrace_outputs/sealed60_v4` | sealed60_v4 | 72 | 2026-09-23T17:53:03.329127+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `c7485eddac8df7592d745ff453839f48f84330c99f143402cba87628882f499a` | `bc77fcd2bca307c293a4b232cc8012e52ccf52417ea67716860927361c9d7a05` |
| `btrace_outputs/sealed60_v5` | sealed60_v5 | 72 | 2026-09-23T22:15:20.758479+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `68b3915c6150a2c26a510a31be47a53158e27a1269c4ae362f7a56421b43afae` | `7d3b2c20059bb4bf586668ca9a05539b3b32eb7473a40b2bc90564cd5b4e76ae` |
| `btrace_outputs/vh_runtime16_v1` | vh_runtime16_v1 | 16 | 2026-09-24T14:35:46.131290+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `3c1c96fcf30293cc7f6d16ffaa0883fc98efef3be143c02d4f90ca3bf268f993` | `2e1fb056701d782c0b95134c86e7a8aa54e5bc2557c978a6be399f4a1f9420c1` |
| `btrace_outputs/vh_combined40_v1` | vh_combined40_v1 | 40 | 2026-09-24T15:20:49.399045+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `03bbe35800e1d5567174136f60f322c17eb44f3e44986ca04ba4b6e2fd428895` | `2be1bb29aba70a240e112cba1e79e05a1e94d407a6447c85ee0890d56276c44f` |
| `btrace_outputs/sealed60_v6` | sealed60_v6 | 72 | 2026-09-26T19:51:53.556257+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `94fdfaf1d47b227525040b661fb5daf4e01bb19662ce40fb12b3d91191516f38` | `d92ca54a79683d49e207161d764c35a1946dc1449e444d8b437b9f8a93a3c902` |
| `btrace_outputs/sealed60_v7` | sealed60_v7 | 72 | 2026-09-26T22:47:13.429681+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `6f16d3c5db46f5d8c26a1ac4e12d08615aa4d61df5bf04a26c50e0faf66602a6` | `a179733a5eddcb20344e830ec74eee5dde128f2aac5018e995d808736e01c436` |
| `btrace_outputs/sealed60_v8` | sealed60_v8 | 72 | 2026-09-27T05:19:53.831952+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `45c6c5bc93fcaba8980e9de8971829e480b94a1bd015b622ad0cc505b5d8a63c` | `50aa19f0785a59997ad0b4b45b82348709178478624132e5edf595c21f5f3957` |
| `btrace_outputs/sealed60_v9` | sealed60_v9 | 72 | 2026-09-27T07:13:57.536243+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `075f33c92d24aabef3ff184da84957941c7a65779aa41b11703dce72c30c5066` | `bb69005a78b150440f545c6ffa7e7362825a46f1f2cf7398baf68f378753b7b0` |
| `btrace_outputs/sealed60_v10` | sealed60_v10 | 72 | 2026-09-27T17:24:03.326847+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `16b7ed347c5e422efc34c0ae9758671275c1ca967154dfd6477f121f060c52cb` | `800d32dd783323f904057f038a325e9377b672e9470ec206fcd0a581dd547fda` |
| `btrace_outputs/sealed60_v11` | sealed60_v11 | 72 | 2026-09-27T22:40:03.347492+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `0249021e41fb17fb951545b5a3875734523ce7d40684393e0abfcf4f5d387138` | `fe7d5ac4f101dc1f553dabe2e6f1fdbbdb00e7ee226b952be7c7ebdd802ec95a` |
| `btrace_outputs/comparison_120` | comparison_120 | 138 | 2026-09-28T23:32:13.453203+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `3ecd3d89568ce771939d86b91cea5694605074c76f9de2c1547200ba71f61565` | `8eb32347fcf089b9b0f2cb1c93aa252e296353ab84afad766422f3ea8f04e464` |
| `btrace_outputs/sealed60_c120_v1` | sealed60_c120_v1 | 60 | 2026-10-01T00:41:24.832864+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `ac4fde305e3023d2e21353140fd0d327f128354056397256cf345bea4978af23` | `31efdd9c53f6084bc013ae8fd22024dad5833336dfb59b842182d282719af918` |
| `btrace_outputs/sealed60_v12` | sealed60_v12 | 72 | 2026-10-04T16:40:45.369587+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `c24d8f34e4941d5fea946508956d18c2ed4b77bda795121ce77c0acc7a3e2d05` | `b9c064f8b050bf652c392773e243fffe94d698cad3420ba6e0268be7d6428499` |
| `btrace_outputs/closed_loop_120` | closed_loop_120 | 138 | 2026-10-04T22:56:10.441524+00:00 | `19e1815a53e27d7caddd7443eaab2d6a7dba3870` | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` | `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` |
| `btrace_outputs/heldout120` ** | heldout120 | 120 | 2026-11-01T22:25:15+00:00 | `90ebb671fc2d39e602ca1ba0be922e51361df1c8` | `5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601` | `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1` |
| `btrace_outputs/masked_parallel_v1` | masked_parallel_v1 | not stated | not stated | `not stated` | `not stated` | `0d2452f5280e052334adae2dda4a98b92d7ab45b8b5cad20cefb7676c40abef4` |
| `btrace_outputs/option3_runtime_benchmark_v1` | option3_runtime_benchmark_v1 | not stated | not stated | `not stated` | `not stated` | `ffbd8f6f9dda9afcd6bc695768b86803cf84941baed43ef4ef0021403a2492b9` |

The marked row is the newest `frozen_utc`. `option3_runtime_benchmark_v1` and `masked_parallel_v1` do not state `n_scenarios`, `frozen_utc`, `git_commit`, or `combined_hash`.

Directories whose `FREEZE_MANIFEST.json` is not a scenario corpus. benchmark_id, n_scenarios, frozen_utc, git_commit, and combined_hash are not stated:

- `btrace_outputs/btrace_strengthening/final_algorithm_freeze_v13`, manifest sha256 `bba571d678f50591bf7c799d8674d95393863e1b6c92bb15b09a018794e7b0cd`
- `btrace_outputs/btrace_strengthening/final_algorithm_freeze_v12`, manifest sha256 `5e1bec7196d697ec8187b7b13786bea6aff965eccb9ef3df03f3136e1d8155a2`
- `btrace_outputs/btrace_strengthening/final_repair_gate_freeze_v2`, manifest sha256 `ed35ff65b6ab39b3b0c6c994ccd4d14aa9dd5394f995fc43b809c07588a5cb0f`
- `btrace_outputs/btrace_strengthening/final_repair_gate_freeze_v1`, manifest sha256 `657b80d4d0be2d48e585452f14f8f034383edf4d2d2d0573106d812d1f133129`

### Combined hash

Recomputed `5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601`. Manifest `5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601`. Match is true. Scenarios 120. Per-scenario mismatches 0.

sha256 of sort_keys JSON (ensure_ascii false) of each of clean_tree, faulted_tree, tree_diff, mutation, oracle, ground_truth_remedy, world_initial, scenario; sha256 of that per-file map; sha256 of the scenario-id map. This is build_corpus.content_hash then holib.sha256_obj.

label computed; unit sha256 hex; artifact `coral_pipeline/btrace_outputs/heldout120/FREEZE_MANIFEST.json`; sha256 `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1`; configuration: heldout120 FREEZE_MANIFEST hashed_files.

## A2. What heldout120 contains

Positives: **120**. Every `oracle.json` has role `causal_positive`. Controls inside this freeze: **0**.

label computed; unit scenarios; artifact `coral_pipeline/btrace_outputs/heldout120/FREEZE_MANIFEST.json`; sha256 `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1`; configuration: heldout120 freeze; role causal_positive on every oracle.json. Rows: scenario. Columns: role.

label computed; unit scenarios; artifact `coral_pipeline/btrace_outputs/heldout120/FREEZE_MANIFEST.json`; sha256 `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1`; configuration: heldout120 oracle.json role. n_scenarios in the freeze is 120 and every oracle role is causal_positive. The later 18-control set heldout_paper/controls is not under btrace_outputs and is not part of this freeze.

Families: STRUCTURAL 20, DEPENDENCY 20, SEMANTIC 20, RUNTIME 20, INITIAL_STATE 20, DECORATOR_MEMORY 20.

Product line, from `oracle.topology`: GEAR 40, LAMP 40, CHAIR 40.

| line | STRUCTURAL | DEPENDENCY | SEMANTIC | RUNTIME | INITIAL_STATE | DECORATOR_MEMORY |
| --- | --- | --- | --- | --- | --- | --- |
| GEAR | 7 | 7 | 6 | 7 | 7 | 6 |
| LAMP | 7 | 6 | 7 | 7 | 6 | 7 |
| CHAIR | 6 | 7 | 7 | 6 | 7 | 7 |

label computed; unit scenarios; artifact `coral_pipeline/btrace_outputs/heldout120/FREEZE_MANIFEST.json`; sha256 `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1`; configuration: heldout120 oracle topology x report_family. Rows: product line. Columns: family.

Base trees: 27.

| base tree | scenarios |
| --- | --- |
| CHAIR_IR0 | 8 |
| CHAIR_R00 | 7 |
| CHAIR_R01 | 7 |
| CHAIR_R02 | 6 |
| CHAIR_R03 | 6 |
| CHAIR_R04 | 6 |
| GEAR_IR0 | 3 |
| GEAR_R00 | 3 |
| GEAR_R01 | 3 |
| GEAR_R02 | 3 |
| GEAR_R03 | 3 |
| GEAR_R04 | 3 |
| GEAR_R05 | 3 |
| GEAR_R06 | 3 |
| GEAR_R07 | 2 |
| GEAR_R09 | 2 |
| GEAR_R10 | 2 |
| GEAR_R11 | 2 |
| GEAR_R12 | 2 |
| GEAR_R13 | 2 |
| GEAR_R16 | 2 |
| GEAR_R17 | 2 |
| LAMP_R00 | 8 |
| LAMP_R01 | 8 |
| LAMP_R02 | 8 |
| LAMP_R04 | 8 |
| LAMP_R05 | 8 |

label computed; unit scenarios; artifact `coral_pipeline/btrace_outputs/heldout120/FREEZE_MANIFEST.json`; sha256 `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1`; configuration: heldout120 oracle base_tree_id. Rows: base_tree_id. Columns: count.

Fault type, subtype, and scenario ids:

| family | fault type | subtype | n | scenario ids |
| --- | --- | --- | --- | --- |
| DECORATOR_MEMORY | inverter_inserted | wrap_guard_in_inverter | 5 | HO-DM01, HO-DM02, HO-DM03, HO-DM04, HO-DM05 |
| DECORATOR_MEMORY | inverter_removed | unwrap_inverter | 5 | HO-DM06, HO-DM07, HO-DM08, HO-DM09, HO-DM10 |
| DECORATOR_MEMORY | memory_substitution | memory_true_to_false | 5 | HO-DM16, HO-DM17, HO-DM18, HO-DM19, HO-DM20 |
| DECORATOR_MEMORY | timeout_duration | decorator_parameter | 5 | HO-DM11, HO-DM12, HO-DM13, HO-DM14, HO-DM15 |
| DEPENDENCY | blocking_prerequisite | insert_blocking_precondition | 6 | HO-DP15, HO-DP16, HO-DP17, HO-DP18, HO-DP19, HO-DP20 |
| DEPENDENCY | missing_behavior | delete_producer_action | 7 | HO-DP01, HO-DP02, HO-DP03, HO-DP04, HO-DP05, HO-DP06, HO-DP07 |
| DEPENDENCY | missing_prerequisite_subtree | delete_prerequisite_subtree_change_tool | 6 | HO-DP09, HO-DP10, HO-DP11, HO-DP12, HO-DP13, HO-DP14 |
| DEPENDENCY | missing_prerequisite_subtree | delete_prerequisite_subtree_put_down | 1 | HO-DP08 |
| INITIAL_STATE | environment_state | remove_initial_predicate | 10 | HO-IS11, HO-IS12, HO-IS13, HO-IS14, HO-IS15, HO-IS16, HO-IS17, HO-IS18, HO-IS19, HO-IS20 |
| INITIAL_STATE | wrong_initial_hold | wrong_initial_hold_relation | 10 | HO-IS01, HO-IS02, HO-IS03, HO-IS04, HO-IS05, HO-IS06, HO-IS07, HO-IS08, HO-IS09, HO-IS10 |
| RUNTIME | drop_object_loss | drop_object_removal | 4 | HO-RT13, HO-RT14, HO-RT15, HO-RT16 |
| RUNTIME | effect_realization | null_effect | 4 | HO-RT05, HO-RT06, HO-RT07, HO-RT08 |
| RUNTIME | execution_failure | block_action | 4 | HO-RT01, HO-RT02, HO-RT03, HO-RT04 |
| RUNTIME | midrun_belief_loss | scheduled_state_removal | 4 | HO-RT09, HO-RT10, HO-RT11, HO-RT12 |
| RUNTIME | running_stall | action_never_completes | 4 | HO-RT17, HO-RT18, HO-RT19, HO-RT20 |
| SEMANTIC | behavior_substitution | replace_action | 5 | HO-SM16, HO-SM17, HO-SM18, HO-SM19, HO-SM20 |
| SEMANTIC | parameter_grounding | consumer | 5 | HO-SM01, HO-SM02, HO-SM03, HO-SM04, HO-SM05 |
| SEMANTIC | parameter_grounding | producer | 5 | HO-SM06, HO-SM07, HO-SM08, HO-SM09, HO-SM10 |
| SEMANTIC | parameter_grounding | split_usage | 5 | HO-SM11, HO-SM12, HO-SM13, HO-SM14, HO-SM15 |
| STRUCTURAL | control_flow_substitution | change_control_flow_type | 4 | HO-ST09, HO-ST10, HO-ST11, HO-ST12 |
| STRUCTURAL | inserted_action | insert_action_node | 4 | HO-ST13, HO-ST14, HO-ST15, HO-ST16 |
| STRUCTURAL | inserted_condition | insert_condition_before_producer | 4 | HO-ST17, HO-ST18, HO-ST19, HO-ST20 |
| STRUCTURAL | misplacement | reparent_subtree | 4 | HO-ST05, HO-ST06, HO-ST07, HO-ST08 |
| STRUCTURAL | ordering | swap_children | 4 | HO-ST01, HO-ST02, HO-ST03, HO-ST04 |

label computed; unit scenarios; artifact `coral_pipeline/btrace_outputs/heldout120/FREEZE_MANIFEST.json`; sha256 `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1`; configuration: heldout120 oracle fault_type, fault_subtype, report_family. Rows: family, fault_type, fault_subtype. Columns: n, scenario_ids.

Compared with the 120 `causal_positive` scenarios in closed_loop_120: no held-out base tree is missing there, and no held-out `fault_type` string is missing there. One subtype is absent from those positives: `missing_prerequisite_subtree` / `delete_prerequisite_subtree_put_down`, scenario HO-DP08. The closed_loop_120 positives of that type all use subtype `delete_prerequisite_subtree_change_tool` (7 scenarios).

label computed; unit scenarios; artifact `coral_pipeline/btrace_outputs/heldout120/FREEZE_MANIFEST.json`; sha256 `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1`; configuration: oracle fault_type+fault_subtype vs closed_loop_120 positives.

## A3. Overlap by content key

For fault types wrong_initial_hold, environment_state, execution_failure, effect_realization, midrun_belief_loss, drop_object_loss: sha256 of sort_keys JSON {tree: faulted_tree, world: world_initial, runtime_faults: scenario.runtime_faults or {}}. For every other fault type, including parameter_grounding_<subtype>: sha256 of the faulted_tree JSON. Same rule as ho120/s1_verify.py.

closed_loop_120, all 138 scenarios: **0** shared content keys. No shared ids.

label computed; unit shared content keys; artifact `coral_pipeline/btrace_outputs/heldout120/FREEZE_MANIFEST.json`; sha256 `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1`; configuration: content key defined above; closed_loop_120 all 138 scenarios. shared scenario ids: none

Earlier corpora are the other freezes with a `frozen_utc` before heldout120. `key kind` is `tree` for a faulted-tree hash and `scenario` for a tree+world+runtime hash.

### sealed60_v9

frozen_utc 2026-09-27T07:13:57.536243+00:00. Readable scenarios 72. Shared content keys 10.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-IS16 | IS004 | scenario |
| HO-SM19 | SM010 | tree |
| HO-DP07 | DP002 | tree |
| HO-DP13 | DP007, DP008 | tree |
| HO-SM14 | SM007 | tree |
| HO-DM03 | DM002 | tree |
| HO-DP19 | DP009 | tree |
| HO-SM04 | SM003 | tree |
| HO-ST11 | ST007 | tree |
| HO-DP06 | DP004 | tree |

### sealed60_c120_v1

frozen_utc 2026-10-01T00:41:24.832864+00:00. Readable scenarios 60. Shared content keys 5.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-RT08 | RT003 | scenario |
| HO-IS15 | IS010 | scenario |
| HO-DM04 | DM008 | tree |
| HO-DM15 | DM002 | tree |
| HO-DP17 | DP008 | tree |

### sealed60_v4

frozen_utc 2026-09-23T17:53:03.329127+00:00. Readable scenarios 72. Shared content keys 10.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-RT11 | RT007 | scenario |
| HO-IS14 | IS005 | scenario |
| HO-RT15 | RT010 | scenario |
| HO-DP05 | DP002 | tree |
| HO-ST17 | ST013 | tree |
| HO-DP13 | DP005 | tree |
| HO-ST20 | ST012 | tree |
| HO-ST11 | ST008 | tree |
| HO-DP10 | DP006, DP007 | tree |
| HO-ST02 | ST003 | tree |

### comparison_120

frozen_utc 2026-09-28T23:32:13.453203+00:00. Readable scenarios 138. Shared content keys 29.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-IS11 | IS011 | scenario |
| HO-RT03 | RT003 | scenario |
| HO-IS19 | IS014 | scenario |
| HO-IS18 | IS012 | scenario |
| HO-IS17 | IS019 | scenario |
| HO-IS01 | IS008 | scenario |
| HO-SM19 | SM017 | tree |
| HO-DP07 | DP007 | tree |
| HO-ST19 | ST019 | tree |
| HO-DP13 | DP014, DP008 | tree |
| HO-ST20 | ST018 | tree |
| HO-DM04 | DM005 | tree |
| HO-SM14 | SM015 | tree |
| HO-DM16 | DM019 | tree |
| HO-SM15 | SM013 | tree |
| HO-DP19 | DP015 | tree |
| HO-ST04 | ST003 | tree |
| HO-DP14 | DP010 | tree |
| HO-DM05 | DM004 | tree |
| HO-DP08 | DP012 | tree |
| HO-ST16 | ST014 | tree |
| HO-DM13 | DM011 | tree |
| HO-DM20 | DM020 | tree |
| HO-SM10 | SM008 | tree |
| HO-DM09 | DM006 | tree |
| HO-ST12 | ST009 | tree |
| HO-ST11 | ST010 | tree |
| HO-DM14 | DM013 | tree |
| HO-DP06 | DP005 | tree |

### sealed60_v12

frozen_utc 2026-10-04T16:40:45.369587+00:00. Readable scenarios 72. Shared content keys 14.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-RT04 | RT002 | scenario |
| HO-RT05 | RT004 | scenario |
| HO-IS17 | IS004 | scenario |
| HO-SM19 | SM010 | tree |
| HO-DP07 | DP002 | tree |
| HO-DP13 | DP007, DP008 | tree |
| HO-ST20 | ST013 | tree |
| HO-SM07 | SM004 | tree |
| HO-DP12 | DP006 | tree |
| HO-DP20 | DP011 | tree |
| HO-SM02 | SM001 | tree |
| HO-ST04 | ST003 | tree |
| HO-DP17 | DP010 | tree |
| HO-DP06 | DP004 | tree |

### sealed60_v2

frozen_utc 2026-09-23T13:18:55.194413+00:00. Readable scenarios 72. Shared content keys 10.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-IS02 | IS002 | scenario |
| HO-IS19 | IS004 | scenario |
| HO-IS09 | IS003 | scenario |
| HO-DP07 | DP003 | tree |
| HO-DP02 | DP004 | tree |
| HO-ST04 | ST003 | tree |
| HO-DP11 | DP007, DP008 | tree |
| HO-DP14 | DP005 | tree |
| HO-DP01 | DP002 | tree |
| HO-DP06 | DP001 | tree |

### sealed60_v5

frozen_utc 2026-09-23T22:15:20.758479+00:00. Readable scenarios 72. Shared content keys 10.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-IS11 | IS004 | scenario |
| HO-IS18 | IS005 | scenario |
| HO-DP07 | DP002 | tree |
| HO-DP13 | DP007, DP008 | tree |
| HO-DM04 | DM001 | tree |
| HO-ST18 | ST012 | tree |
| HO-RT17 | RT011 | tree |
| HO-SM16 | SM011 | tree |
| HO-SM20 | SM010 | tree |
| HO-DP06 | DP004 | tree |

### vh_runtime16_v1

frozen_utc 2026-09-24T14:35:46.131290+00:00. Readable scenarios 16. Shared content keys 0.

No shared ids.

### sealed60_v1

frozen_utc 2026-09-23T02:03:11.826925+00:00. Readable scenarios 72. Shared content keys 5.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-IS17 | IS004 | scenario |
| HO-DP13 | DP008 | tree |
| HO-DP08 | DP006 | tree |
| HO-DM01 | DM001 | tree |
| HO-DP04 | DP001 | tree |

### closed_loop_120

frozen_utc 2026-10-04T22:56:10.441524+00:00. Readable scenarios 138. Shared content keys 0.

No shared ids.

### sealed60_v3

frozen_utc 2026-09-23T15:04:25.166127+00:00. Readable scenarios 72. Shared content keys 4.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-IS12 | IS005 | scenario |
| HO-IS20 | IS004 | scenario |
| HO-DM15 | DM005 | tree |
| HO-DP03 | DP001 | tree |

### v13_benchmark_120

frozen_utc 2026-09-23T01:10:58.077053+00:00. Readable scenarios 120. Shared content keys 8.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-RT08 | RT005 | scenario |
| HO-DP18 | DP015 | tree |
| HO-RT20 | RT019 | tree |
| HO-ST01 | ST005 | tree |
| HO-SM14 | SM013 | tree |
| HO-DM10 | DM005 | tree |
| HO-DP15 | DP016 | tree |
| HO-DM17 | DM010 | tree |

### sealed60_v7

frozen_utc 2026-09-26T22:47:13.429681+00:00. Readable scenarios 72. Shared content keys 8.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-IS15 | IS004 | scenario |
| HO-DM18 | DM006 | tree |
| HO-DP07 | DP002 | tree |
| HO-DP13 | DP007, DP008 | tree |
| HO-ST14 | ST011 | tree |
| HO-ST07 | ST004 | tree |
| HO-SM18 | SM010 | tree |
| HO-DP06 | DP004 | tree |

### sealed60_v11

frozen_utc 2026-09-27T22:40:03.347492+00:00. Readable scenarios 72. Shared content keys 7.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-IS08 | IS003 | scenario |
| HO-SM19 | SM010 | tree |
| HO-DP07 | DP002 | tree |
| HO-DP13 | DP007, DP008 | tree |
| HO-DM02 | DM002 | tree |
| HO-ST11 | ST007 | tree |
| HO-DP06 | DP004 | tree |

### sealed60_v8

frozen_utc 2026-09-27T05:19:53.831952+00:00. Readable scenarios 72. Shared content keys 5.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-DP07 | DP002 | tree |
| HO-DP13 | DP007, DP008 | tree |
| HO-DP19 | DP009 | tree |
| HO-ST11 | ST007 | tree |
| HO-DP06 | DP004 | tree |

### sealed60_v10

frozen_utc 2026-09-27T17:24:03.326847+00:00. Readable scenarios 72. Shared content keys 6.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-SM19 | SM010 | tree |
| HO-DP07 | DP002 | tree |
| HO-DP13 | DP007, DP008 | tree |
| HO-DM19 | DM006 | tree |
| HO-ST11 | ST007 | tree |
| HO-DP06 | DP004 | tree |

### sealed60_v6

frozen_utc 2026-09-26T19:51:53.556257+00:00. Readable scenarios 72. Shared content keys 11.

| held-out ids | other ids | key kind |
| --- | --- | --- |
| HO-IS07 | IS001 | scenario |
| HO-SM19 | SM011 | tree |
| HO-DP07 | DP002 | tree |
| HO-ST15 | ST011 | tree |
| HO-DP13 | DP007, DP008 | tree |
| HO-ST03 | ST002 | tree |
| HO-DP19 | DP009 | tree |
| HO-DM12 | DM005 | tree |
| HO-SM17 | SM010 | tree |
| HO-SM10 | SM004 | tree |
| HO-DP06 | DP004 | tree |

### vh_combined40_v1

frozen_utc 2026-09-24T15:20:49.399045+00:00. Readable scenarios 40. Shared content keys 0.

No shared ids.

option3_runtime_benchmark_v1 and masked_parallel_v1: **cannot compute**. Their scenario directories have no `faulted_tree.json`, so the content key cannot be formed.

- option3_runtime_benchmark_v1: scenarios exist but faulted_tree.json is absent, so the content key cannot be computed. Search: `coral_pipeline/btrace_outputs/option3_runtime_benchmark_v1/scenarios/*/faulted_tree.json`.
- masked_parallel_v1: scenarios exist but faulted_tree.json is absent. Search: `coral_pipeline/btrace_outputs/masked_parallel_v1/scenarios/*/faulted_tree.json`.

## B. Diagnosis on heldout120

B1 through B5 use the 18-flag run `btrace_outputs/heldout120/v1_2_18flag/diagnosis/ho18`, scored in `heldout_paper/step1/DIAGNOSIS_18FLAG.json` and `step2/BASELINES.json`. The earlier canonical pass in `heldout120/diagnosis/` is a different configuration and is not these tables.

### B1. Strict and loose buckets

| method | name | strict correct | strict wrong | strict unknown | strict multiple | loose correct | loose wrong | loose unknown | loose multiple |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M0 | failed node | 14 | 106 | 0 | 0 | 29 | 91 | 0 | 0 |
| M1 | status but-for | 0 | 3 | 117 | 0 | 0 | 3 | 117 | 0 |
| M2 | LLM diagnoser | 14 | 106 | 0 | 0 | 29 | 91 | 0 | 0 |
| B1 | earliest gap | 10 | 79 | 31 | 0 | 15 | 74 | 31 | 0 |
| B2 | parameter mismatch | 0 | 0 | 120 | 0 | 0 | 0 | 120 | 0 |
| B1P | earliest-gap predicate variant | 10 | 79 | 31 | 0 | 15 | 74 | 31 | 0 |
| BTCause | BTCause | 91 | 1 | 17 | 11 | 77 | 15 | 17 | 11 |

label transcribed; unit scenarios; artifact `coral_pipeline/heldout_paper/step2/BASELINES.json`; sha256 `6493a4d87ad8d52787e944c9087cdbca6194ada1a2192a7a1818dc1d8702c808`; configuration: heldout120 18-flag diagnosis ho18; SCORE-003 strict and the loose bucket in the same score file; corpus combined_hash 5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601. Rows: method. Columns: strict and loose CORRECT, WRONG, UNKNOWN, MULTIPLE.

Union of the five baselines M0, M1, M2, B1, and B2, strict CORRECT: **14**.

HO-DP15, HO-DP16, HO-DP17, HO-DP18, HO-DP19, HO-DP20, HO-RT17, HO-RT18, HO-RT19, HO-RT20, HO-ST17, HO-ST18, HO-ST19, HO-ST20

The stored six-baseline union, which also includes B1P, is the same 14 ids.

label computed; unit scenarios; artifact `coral_pipeline/heldout_paper/step2/BASELINES.json`; sha256 `6493a4d87ad8d52787e944c9087cdbca6194ada1a2192a7a1818dc1d8702c808`; configuration: heldout120 18-flag diagnosis ho18; SCORE-003 strict and the loose bucket in the same score file; corpus combined_hash 5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601 strict CORRECT. Union of M0, M1, M2, B1, B2. B1P's strict-CORRECT set does not add any scenario, so the six-baseline union stored in the file is the same 14 ids.

Controls that named a cause:

| set | n | BTCause | M2 | M0 | M1 | B1 | B1P | B2 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| new HO-NC01–18 | 18 | 0 | 18 | not stated | not stated | not stated | not stated | not stated |
| original controls | 18 | 0 | 18 | not stated | not stated | not stated | not stated | not stated |

label transcribed; unit controls; artifact `coral_pipeline/heldout_paper/step3/CONTROLS.json`; sha256 `1666bc4a99cb4e92c62af00acf430f1f2f397e5313607ede15a1b81f18ccd97c`; configuration: new controls heldout_paper/controls (HO-NC01-18); original controls are the closed_loop_120 negative controls scored under the 18-flag record.

### B2. Strict correct counts

Each family has 20 scenarios.

| family | M0 | M1 | M2 | B1 | B2 | B1P | BTCause |
| --- | --- | --- | --- | --- | --- | --- | --- |
| STRUCTURAL | 4 | 0 | 4 | 4 | 0 | 4 | 20 |
| DEPENDENCY | 6 | 0 | 6 | 6 | 0 | 6 | 20 |
| SEMANTIC | 0 | 0 | 0 | 0 | 0 | 0 | 15 |
| RUNTIME | 4 | 0 | 4 | 0 | 0 | 0 | 4 |
| INITIAL_STATE | 0 | 0 | 0 | 0 | 0 | 0 | 17 |
| DECORATOR_MEMORY | 0 | 0 | 0 | 0 | 0 | 0 | 15 |

label computed; unit scenarios; artifact `coral_pipeline/heldout_paper/step2/BASELINES.json`; sha256 `6493a4d87ad8d52787e944c9087cdbca6194ada1a2192a7a1818dc1d8702c808`; configuration: heldout120 18-flag diagnosis ho18; SCORE-003 strict and the loose bucket in the same score file; corpus combined_hash 5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601. Rows: family. Columns: ['M0', 'M1', 'M2', 'B1', 'B2', 'B1P', 'BTCause'].

| fault type | n | M0 | M1 | M2 | B1 | B2 | B1P | BTCause |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| behavior_substitution | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 5 |
| blocking_prerequisite | 6 | 6 | 0 | 6 | 6 | 0 | 6 | 6 |
| control_flow_substitution | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| drop_object_loss | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| effect_realization | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| environment_state | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 |
| execution_failure | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| inserted_action | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| inserted_condition | 4 | 4 | 0 | 4 | 4 | 0 | 4 | 4 |
| inverter_inserted | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 5 |
| inverter_removed | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 5 |
| memory_substitution | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 5 |
| midrun_belief_loss | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| misplacement | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| missing_behavior | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 7 |
| missing_prerequisite_subtree | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 7 |
| ordering | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| parameter_grounding_consumer | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 5 |
| parameter_grounding_producer | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| parameter_grounding_split_usage | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 5 |
| running_stall | 4 | 4 | 0 | 4 | 0 | 0 | 0 | 0 |
| timeout_duration | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| wrong_initial_hold | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 7 |

label computed; unit scenarios; artifact `coral_pipeline/heldout_paper/step2/BASELINES.json`; sha256 `6493a4d87ad8d52787e944c9087cdbca6194ada1a2192a7a1818dc1d8702c808`; configuration: heldout120 18-flag diagnosis ho18; SCORE-003 strict and the loose bucket in the same score file; corpus combined_hash 5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601 fault type is parameter_grounding_<subtype> when oracle fault_type is parameter_grounding. Rows: fault_type. Columns: ['M0', 'M1', 'M2', 'B1', 'B2', 'B1P', 'BTCause'].

### B3. Path by strict verdict

| decision path | CORRECT | WRONG | UNKNOWN | MULTIPLE |
| --- | --- | --- | --- | --- |
| single root after ancestry | 53 | 1 | 0 | 0 |
| narrowed by precedence rules | 38 | 0 | 0 | 0 |
| MULTIPLE | 0 | 0 | 0 | 11 |
| UNKNOWN | 0 | 0 | 17 | 0 |

label computed; unit scenarios; artifact `coral_pipeline/heldout_paper/step1/DIAGNOSIS_18FLAG.json`; sha256 `613a6b68c9ff2b5f555dcfd9f0458d03c3cb5cc8de3dbc9706663b0a58166c9e`; configuration: heldout120 18-flag diagnosis ho18; SCORE-003 strict and the loose bucket in the same score file; corpus combined_hash 5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601. Rows: decision_path. Columns: ['CORRECT', 'WRONG', 'UNKNOWN', 'MULTIPLE'].

Each rule's fire count is the number of scenarios whose `rules_fired` list contains it.

| rule | scenarios fired | list entries | scenarios applied | scenarios decided | decided and strict CORRECT |
| --- | --- | --- | --- | --- | --- |
| a6_specificity_tiebreak | 20 | 20 | 0 | 0 | 0 |
| a7_validation_strength | 11 | 11 | 11 | 11 | 11 |
| h3_check_preserving | 5 | 5 | 5 | 5 | 5 |
| identical_proposition_collapse | 4 | 8 | 4 | 4 | 4 |
| l3_cross_kind_precedence | 13 | 13 | 5 | 5 | 5 |
| l3s_same_kind_structural_precedence | 15 | 15 | 2 | 2 | 2 |
| q1_deferred_to_missing_behavior_root | 4 | 4 | 4 | 4 | 4 |
| q1_supersedes_state_requirement | 10 | 10 | 10 | 7 | 7 |
| q1_wrong_initial_co_roots | 3 | 3 | 3 | 3 | 0 |

label computed; unit scenarios; artifact `coral_pipeline/heldout_paper/step1/DIAGNOSIS_18FLAG.json`; sha256 `613a6b68c9ff2b5f555dcfd9f0458d03c3cb5cc8de3dbc9706663b0a58166c9e`; configuration: heldout120 18-flag diagnosis ho18; SCORE-003 strict and the loose bucket in the same score file; corpus combined_hash 5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601. Rows: rule. Columns: scenarios_in_which_it_fired, fired_list_entries, scenarios_in_which_it_applied, scenarios_it_decided, of_which_strict_CORRECT. Fire count is the number of scenarios whose rules_fired list contains the rule. identical_proposition_collapse is listed twice inside rules_fired on HO-SM11, HO-SM12, HO-SM13, and HO-SM14, so list entries are 8 and scenarios are 4. a6_specificity_tiebreak fires on 20 scenarios and is applied on 0.

### B4. Correct roots

Of the 91 strict-CORRECT roots, read from `step16` `primary_root_cause`:

| class | roots |
| --- | --- |
| established by escalation replay | 52 |
| escalation replay recorded as confirmation | 14 |
| confirmed by validation replay | 21 |
| symbolic only | 4 |

Read step16 primary_root_cause of each strict-CORRECT scenario. established_by_escalation_replay: validation_method EXECUTABLE_REPLAY_RESOLVED_UNKNOWN and replay_status REPLAY_RESOLVED_SYMBOLIC_UNKNOWN. escalation_replay_recorded_as_confirmation: same validation_method and replay_status CONFIRMS_SYMBOLIC_CAUSE. confirmed_by_validation_replay: replay_status CONFIRMS_SYMBOLIC_CAUSE, validation_class EXECUTABLE_REPLAY_CONFIRMED, and validation_method is not EXECUTABLE_REPLAY_RESOLVED_UNKNOWN. symbolic_only: the remaining strict-CORRECT roots.

Symbolic-only ids: HO-RT01, HO-RT02, HO-RT03, HO-RT04.

label computed; unit strict-CORRECT roots; artifact `coral_pipeline/btrace_outputs/heldout120/v1_2_18flag/diagnosis/ho18/raw_btrace/<id>/step16_final_causal_diagnosis.json`; sha256 `613a6b68c9ff2b5f555dcfd9f0458d03c3cb5cc8de3dbc9706663b0a58166c9e`; configuration: heldout120 18-flag diagnosis ho18; SCORE-003 strict and the loose bucket in the same score file; corpus combined_hash 5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601. Rows: class. Columns: count. 91 strict-CORRECT roots. The 14 escalation replays recorded as CONFIRMS_SYMBOLIC_CAUSE are not folded into either of the other two replay classes. Symbolic-only ids: HO-RT01, HO-RT02, HO-RT03, HO-RT04

### B5. Wrong and abstained

Abstained means strict UNKNOWN or strict MULTIPLE.

Wrong, 1 scenario:

- HO-RT06, effect_realization (null_effect), RUNTIME

UNKNOWN, 17 scenarios:

- HO-DM11, timeout_duration (decorator_parameter), DECORATOR_MEMORY
- HO-DM12, timeout_duration (decorator_parameter), DECORATOR_MEMORY
- HO-DM13, timeout_duration (decorator_parameter), DECORATOR_MEMORY
- HO-DM14, timeout_duration (decorator_parameter), DECORATOR_MEMORY
- HO-DM15, timeout_duration (decorator_parameter), DECORATOR_MEMORY
- HO-RT05, effect_realization (null_effect), RUNTIME
- HO-RT07, effect_realization (null_effect), RUNTIME
- HO-RT08, effect_realization (null_effect), RUNTIME
- HO-RT17, running_stall (action_never_completes), RUNTIME
- HO-RT18, running_stall (action_never_completes), RUNTIME
- HO-RT19, running_stall (action_never_completes), RUNTIME
- HO-RT20, running_stall (action_never_completes), RUNTIME
- HO-SM06, parameter_grounding_producer (producer), SEMANTIC
- HO-SM07, parameter_grounding_producer (producer), SEMANTIC
- HO-SM08, parameter_grounding_producer (producer), SEMANTIC
- HO-SM09, parameter_grounding_producer (producer), SEMANTIC
- HO-SM10, parameter_grounding_producer (producer), SEMANTIC

MULTIPLE, 11 scenarios:

- HO-IS02, wrong_initial_hold (wrong_initial_hold_relation), INITIAL_STATE
- HO-IS04, wrong_initial_hold (wrong_initial_hold_relation), INITIAL_STATE
- HO-IS09, wrong_initial_hold (wrong_initial_hold_relation), INITIAL_STATE
- HO-RT09, midrun_belief_loss (scheduled_state_removal), RUNTIME
- HO-RT10, midrun_belief_loss (scheduled_state_removal), RUNTIME
- HO-RT11, midrun_belief_loss (scheduled_state_removal), RUNTIME
- HO-RT12, midrun_belief_loss (scheduled_state_removal), RUNTIME
- HO-RT13, drop_object_loss (drop_object_removal), RUNTIME
- HO-RT14, drop_object_loss (drop_object_removal), RUNTIME
- HO-RT15, drop_object_loss (drop_object_removal), RUNTIME
- HO-RT16, drop_object_loss (drop_object_removal), RUNTIME

label computed; unit scenarios; artifact `coral_pipeline/heldout_paper/step1/DIAGNOSIS_18FLAG.json`; sha256 `613a6b68c9ff2b5f555dcfd9f0458d03c3cb5cc8de3dbc9706663b0a58166c9e`; configuration: heldout120 18-flag diagnosis ho18; SCORE-003 strict and the loose bucket in the same score file; corpus combined_hash 5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601 strict. Rows: scenario. Columns: fault_type, subtype, family.

### B6. Configuration

Scored run: v1_2_18flag/diagnosis/ho18, the run scored in B1-B5. Flags armed: 71. `differs_from_record`: empty. Record: `coral_pipeline/btrace_outputs/final/arms/frozen/scenarios/DM006/D1/attempt_1/flags.json`.

Provenance sha256 printed in the v1.2 log for that flag set: `dc3db3270b20f32d22468672607e7608d6cbab2a1ad62cf16b177122590b99e4`. Byte sha256 of the record file: `e1ad640c468677c7c1c8b8b0805a7a2def7ce108781eba77bb5fb9951c723e02`. Byte sha256 of `FLAGS_AT_RUN.json`: `7fca95cf9c73515fb0592d0d5df168782b6c3b30dfbc44bac6d8749723a03777`.

Run time: **345 seconds** for 120 diagnoses. Log start `2026-11-02T05:29:45+00:00`. Log line: `ho18: 120 diagnoses in 345s`.

coral_pipeline/btrace_outputs/heldout120/diagnosis is an earlier canonical v13 pass (RUN_INDEX.json, elapsed_seconds 396.86). It is not the run scored in B1-B5.

label transcribed; unit seconds for wall_time; sha256 for provenance; artifact `coral_pipeline/btrace_outputs/heldout120/v1_2_18flag/diagnosis/ho18/FLAGS_AT_RUN.json`; sha256 `7fca95cf9c73515fb0592d0d5df168782b6c3b30dfbc44bac6d8749723a03777`; configuration: 18-flag frozen stack, 71 BTRACE flags, equal to the development frozen record. The log's flag-set sha256 is the value printed at gate time. It is not the raw-file sha256 of flags.json or of FLAGS_AT_RUN.json; both file hashes are reported separately.

## C. Repair

### C1. Typed repair

| edits built | goal reached | fault removed | removed after a strict-CORRECT diagnosis | sidesteps | behaves like clean | completion | model calls |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 95 | 95 | 91 | 83 | 4 | 82 | 0.881944 | 0 |

Fault removed by diagnosis bucket: CORRECT 83, MULTIPLE 3, UNKNOWN 5. Sidestep ids: HO-ST17, HO-ST18, HO-ST19, HO-ST20. `REPAIR.json` rounds completion to 0.8819; the column stores 0.881944.

label transcribed; unit scenarios, except completion which is a mean rate; artifact `coral_pipeline/btrace_outputs/heldout120/v1_2_18flag/COLUMN_ho18_det.json`; sha256 `5153f338cfdbe8a8b9127a412e4083ca00099688fe80c765692f45d896c9bd6c`; configuration: v1_2_18flag arms/frozen typed repair (D1), diagnosis source ho18, 0 model calls. goal_reached, strict_success 91, behavioural_success 82, and mean_completion 0.881944 are the column totals. REPAIR.json records the same counts and rounds completion to 0.8819. fault_removed_after_correct_diagnosis is REPAIR fault_removed_by_diagnosis.CORRECT.

Edit kinds:

| edit kind | count |
| --- | --- |
| STATE_INITIALIZATION_REPAIR | 20 |
| INSERT_BEHAVIOR | 14 |
| REBIND_PARAMETER | 10 |
| REMOVE_NODE | 10 |
| WRAP_INVERTER | 9 |
| REPLACE_BEHAVIOR | 5 |
| SET_DECORATOR_PARAMETER | 5 |
| SET_SEQUENCE_MEMORY | 5 |
| UNWRAP_INVERTER | 5 |
| MOVE_NODE | 4 |
| ORDER_REPAIR | 4 |
| REPLACE_CONTROL_NODE | 4 |

Sum 95.

label computed; unit edits; artifact `coral_pipeline/btrace_outputs/heldout120/v1_2_18flag/arms/frozen/scenarios/<id>/D1/summary.json`; sha256 `5153f338cfdbe8a8b9127a412e4083ca00099688fe80c765692f45d896c9bd6c`; configuration: v1_2_18flag arms/frozen typed repair (D1), diagnosis source ho18, 0 model calls. Rows: edit_kind. Columns: count. Sum of counts is 95, equal to edits built.

Blocking reasons by family:

| family | reason | scenarios |
| --- | --- | --- |
| RUNTIME | kind_has_no_applier | 12 |
| RUNTIME | multiple_applicable_none_selected | 8 |
| SEMANTIC | multiple_applicable_none_selected | 5 |

label computed; unit scenarios; artifact `coral_pipeline/btrace_outputs/heldout120/v1_2_18flag/arms/frozen/scenarios/<id>/D1/summary.json`; sha256 `a2d5755d244a8bef0d8de59931a561995fa80909c36aecf19c0f98805d0fef18`; configuration: v1_2_18flag arms/frozen typed repair (D1), diagnosis source ho18, 0 model calls. Rows: family. Columns: blocking_reason.

### C2. Typed repair by family

One typed run, so the stored mean is the count. Each family has 20 scenarios.

| family | fault removed | behaves like clean |
| --- | --- | --- |
| STRUCTURAL | 16.0 | 20.0 |
| DEPENDENCY | 20.0 | 7.0 |
| SEMANTIC | 15.0 | 15.0 |
| RUNTIME | 0.0 | 0.0 |
| INITIAL_STATE | 20.0 | 20.0 |
| DECORATOR_MEMORY | 20.0 | 20.0 |

label transcribed; unit scenarios (one run, so the stored mean equals the count); artifact `coral_pipeline/heldout_paper/step5/REPAIR.json`; sha256 `a2d5755d244a8bef0d8de59931a561995fa80909c36aecf19c0f98805d0fef18`; configuration: v1_2_18flag arms/frozen typed repair (D1), diagnosis source ho18, 0 model calls. Rows: family. Columns: fault_removed_mean, behaves_like_clean_mean, n.

### C3. Model arms

Runs that exist:

- model-only: 3 repeats, heldout120/loop/*/llm/A round 1, scored paper_tables/COLUMN_ho_llm_A_rep1-3.json
- model-assisted one-shot: 3 runs, heldout_paper/raw/oneshot18/run1-3
- fixed-diagnosis loop, 18-flag diagnosis (main): 3 runs, v1_2_18flag/hybrid_diag18, COLUMN_ho18s_la_run1-3.json
- fixed-diagnosis loop, canonical diagnosis: 3 runs, v1_2_18flag/hybrid, COLUMN_ho18_la_run1-3.json

| arm | run | fault removed | behaves like clean | completion | mission complete | sidesteps |
| --- | --- | --- | --- | --- | --- | --- |
| model-only | 1 | 63 | 62 | 0.7292 | 68 | 5 |
| model-only | 2 | 62 | 59 | 0.7063 | 64 | 2 |
| model-only | 3 | 61 | 56 | 0.7021 | 62 | 1 |
| model-only | mean | 62.0 | 59.0 | 0.7125 | 64.6667 | 2.6667 |
| one-shot | 1 | 94 | 85 | 0.8958 | 99 | 5 |
| one-shot | 2 | 95 | 86 | 0.8979 | 100 | 5 |
| one-shot | 3 | 95 | 85 | 0.8965 | 100 | 5 |
| one-shot | mean | 94.6667 | 85.3333 | 0.8967 | 99.6667 | 5.0 |
| loop, 18-flag diagnosis | 1 | 99 | 88 | 0.9201 | 104 | 5 |
| loop, 18-flag diagnosis | 2 | 98 | 87 | 0.9132 | 103 | 5 |
| loop, 18-flag diagnosis | 3 | 98 | 88 | 0.9174 | 103 | 5 |
| loop, 18-flag diagnosis | mean | 98.3333 | 87.6667 | 0.9169 | 103.3333 | 5.0 |
| loop, canonical diagnosis | 1 | 97 | 87 | 0.9076 | 104 | 7 |
| loop, canonical diagnosis | 2 | 99 | 87 | 0.916 | 104 | 5 |
| loop, canonical diagnosis | 3 | 98 | 87 | 0.9132 | 103 | 5 |
| loop, canonical diagnosis | mean | 98.0 | 87.0 | 0.9123 | 103.6667 | 5.6667 |

| arm | model calls | prompt tokens | completion tokens | cost usd |
| --- | --- | --- | --- | --- |
| model-only | 360 | 2306406 | 364742 | 9.41 |
| one-shot | 75 | 521517 | 72194 | 2.03 |
| loop, 18-flag diagnosis | 239 | 1673541 | 236730 | 6.55 |
| loop, canonical diagnosis | 252 | 1755012 | 241025 | 6.8 |

label transcribed; unit scenarios; tokens; usd; artifact `coral_pipeline/heldout_paper/step5/REPAIR.json`; sha256 `a2d5755d244a8bef0d8de59931a561995fa80909c36aecf19c0f98805d0fef18`; configuration: pure LLM, policy A round 1, closed_loop_120 LA flags, canonical-diagnosis prompt.

label transcribed; unit scenarios; tokens; usd; artifact `coral_pipeline/heldout_paper/step5/REPAIR.json`; sha256 `a2d5755d244a8bef0d8de59931a561995fa80909c36aecf19c0f98805d0fef18`; configuration: typed edit then one model shot, 18-flag diagnosis, 3 runs.

label transcribed; unit scenarios; tokens; usd; artifact `coral_pipeline/heldout_paper/step5/REPAIR.json`; sha256 `a2d5755d244a8bef0d8de59931a561995fa80909c36aecf19c0f98805d0fef18`; configuration: hybrid_diag18, diagnosis read from ho18 and not recomputed.

label transcribed; unit scenarios; tokens; usd; artifact `coral_pipeline/heldout_paper/step5/REPAIR.json`; sha256 `a2d5755d244a8bef0d8de59931a561995fa80909c36aecf19c0f98805d0fef18`; configuration: v1_2_18flag/hybrid, canonical diagnosis held fixed.

### C4. Six-kind and nine-kind versions

A six-kind run on this corpus is **not stated**. The kind counts named in `analysis/PAPER_FORMAT_TABLES.md` and `heldout_paper/step9/STEP1_PRECOMPUTE_ho138.json` are 7 and 9.

label transcribed; unit runs; artifact `coral_pipeline/btrace_outputs/heldout120/analysis/PAPER_FORMAT_TABLES.md`; sha256 `dee7aa0ecdb9829c0ae95c08e2a152a2dddc3810eabe5ee92acf945d6920fa70`; configuration: search of heldout120 analysis and heldout_paper for a six-kind repair run. No six-kind run is named. The kind counts the artifacts do name, on this corpus, are 7 (closed_loop_120 LA flags, used by the original LLM and hybrid loops) and 9 (z345 deterministic arm).

The nine-kind z345 deterministic open loop was run. `paper_tables/COLUMN_ho_det.json`:

| fault removed (strict success) | goal reached | behaves like clean | completion | sidestep verdicts | validated verdicts |
| --- | --- | --- | --- | --- | --- |
| 78 | 82 | 69 | 0.794444 | 4 | 78 |

label transcribed; unit scenarios; completion is a mean rate; artifact `coral_pipeline/btrace_outputs/heldout120/paper_tables/COLUMN_ho_det.json`; sha256 `a7fe12005b218f0b5089cea6c37a575d64e8b1cd8bbf0103dd728cddaec994f3`; configuration: z345 deterministic open loop, described as 9 repair kinds in PAPER_FORMAT_TABLES.md footnote 3. The column scores the open-loop deterministic arm (source paths are open_loop_raw/det). strict_success 78, goal_reached 82, behavioural_success 69, mean_completion 0.794444, verdict VALIDATED 78, verdict SIDESTEP 4.

### C5. Diagnosis guides the model

This experiment was run, on the z345 stack, over the 120 held-out scenarios plus 18 new controls. It was not run on the 18-flag stack.

Subset sizes: S 82, H 21, excluded 17, ALL 120, controls 18.

| arm | subset | n | goal all 5 | goal at least 1 | V3 all 5 | V3 at least 1 |
| --- | --- | --- | --- | --- | --- | --- |
| AN-listed | S | 82 | 67 | 68 | 66 | 66 |
| AN-free | S | 82 | 60 | 65 | 53 | 61 |
| AN-nodiag | S | 82 | 24 | 31 | 24 | 30 |
| AN-listed | H | 21 | 0 | 0 | 0 | 0 |
| AN-free | H | 21 | 0 | 0 | 0 | 0 |
| AN-nodiag | ALL | 120 | 24 | 31 | 24 | 30 |
| D1 z345 on HO-138 | S | 82 | 82 | 82 | 78 | 78 |

`REPORT_ho138.json` writes a D1 row with n 79, goal all-5 78, and V3 all-5 73. The held-out D1 row above is `STEP9.json` `d1_row_ho138`: n 82, goal 82, V3 78.

label transcribed; unit scenarios; artifact `coral_pipeline/heldout_paper/step9/STEP1_PRECOMPUTE_ho138.json`; sha256 `dea6abb5e3a4260a0b4c136baad774ad8ad188c8cd1c91bb39275d64478f471c`; configuration: HO-138 step 9, z345 stack, not the 18-flag stack. Rows: subset. Columns: n.

label transcribed; unit scenarios; artifact `coral_pipeline/heldout_paper/step9/REPORT_ho138.json`; sha256 `8a6151728955c81778a86c2231a0abd16dd21683234e18803c11102f52892e6f`; configuration: z345 action-naming study on HO-120 plus 18 new controls. AN rows from REPORT_ho138.json. D1 row from STEP9.json d1_row_ho138..

### C6. Policy B, the re-diagnosing loop

coral_pipeline/btrace_outputs/heldout120/loop/<id>/{det,llm,hybrid}/B. Not run under the 18-flag hybrid_diag18 directory (that tree has run1-3 only).

original held-out closed loop. Deterministic, LLM, and hybrid each have policy B. LLM and hybrid have 3 repeats. Deterministic is one pass.

Final scored trees:

| column | goal | fault removed | sidesteps | behaves like clean | completion |
| --- | --- | --- | --- | --- | --- |
| COLUMN_ho_hyb_B_rep1.json | 109 | 95 | 14 | 91 | 0.934028 |
| COLUMN_ho_hyb_B_rep2.json | 109 | 95 | 14 | 95 | 0.936111 |
| COLUMN_ho_hyb_B_rep3.json | 107 | 92 | 15 | 92 | 0.922917 |
| COLUMN_ho_llm_B_rep1.json | 66 | 63 | 3 | 60 | 0.711806 |
| COLUMN_ho_llm_B_rep2.json | 67 | 63 | 4 | 59 | 0.720139 |
| COLUMN_ho_llm_B_rep3.json | 62 | 60 | 2 | 56 | 0.691667 |

Means computed from those column totals. Hybrid goal (109+109+107)/3 = 325/3, removed (95+95+92)/3 = 94, sidesteps (14+14+15)/3 = 43/3. LLM goal (66+67+62)/3 = 65, removed (63+63+60)/3 = 62, sidesteps (3+4+2)/3 = 3.

label computed; unit scenarios; artifact `coral_pipeline/btrace_outputs/heldout120/paper_tables/COLUMN_ho_*_B_rep*.json`; sha256 `COLUMN_ho_hyb_B_rep1.json=fe4d7044f4f00129123337a9bb86499ac2c0f7986b69ab6dee84a85c5d7b4e66; COLUMN_ho_hyb_B_rep2.json=e36a3cf98952895e3aa5d5f7a063d0b9142bfbb4a851fdac023ec32f31561c8e; COLUMN_ho_hyb_B_rep3.json=c5ec89331ad6bf3ecb591ee363ab3cfbb95ea659503d73e5c2f7a87d0623d8cb; COLUMN_ho_llm_B_rep1.json=c1754cd980516e1e4baeeee5a2ae4d0c19be84734a58b15b3e3422d8bfed0d0c; COLUMN_ho_llm_B_rep2.json=820ed2f3c6786b0a39ce756a8e2c5fe04ca1e5f7893661a0c595a92f7dec8c58; COLUMN_ho_llm_B_rep3.json=23ad0fbd70b025cc3a9dee654d6e36724f2fa05afa8f1a12620a51d7920e5c18`; configuration: policy B final tree, development scorer. v3 is fault removed. goal_reached is the goal. sidestep is verdict SIDESTEP..

By attempt, from `loop.json`. Round 0 is the faulted baseline and is omitted.

| mode | round | loops that reached it | goal | validated | sidestep |
| --- | --- | --- | --- | --- | --- |
| det | 1 | 120 | 82 | 78 | 4 |
| hybrid | 1 | 360 | 271 | 253 | 18 |
| hybrid | 2 | 89 | 48 | 24 | 24 |
| hybrid | 3 | 41 | 6 | 5 | 1 |
| hybrid | 4 | 35 | 1 | 0 | 1 |
| hybrid | 5 | 34 | 1 | 1 | 0 |
| llm | 1 | 360 | 195 | 186 | 9 |
| llm | 2 | 165 | 26 | 19 | 7 |
| llm | 3 | 139 | 17 | 11 | 6 |
| llm | 4 | 122 | 7 | 6 | 1 |
| llm | 5 | 115 | 3 | 3 | 0 |

No separate scored column file points at loop/.../det/B. The loop.json attempt-1 totals are goal 82, VALIDATED 78, SIDESTEP 4, of 120 loops, and no loop continues past round 1.

label computed; unit rounds; artifact `coral_pipeline/btrace_outputs/heldout120/loop/<id>/<mode>/B/**/loop.json`; sha256 `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1`; configuration: policy B. Round 0 is the faulted baseline and is excluded. goal is sim.study_goal. validated is verdict VALIDATED. sidestep is verdict SIDESTEP. present is how many loops reached that round.. Rows: mode and round. Columns: present, goal, validated, sidestep.

Diagnosis drift: deterministic 0 of 120, hybrid 64 of 360, LLM 114 of 360.

label computed; unit loops; artifact `coral_pipeline/btrace_outputs/heldout120/loop/<id>/<mode>/B/**/loop.json`; sha256 `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1`; configuration: policy B final.diagnosis_drift.

## D. Physics

### D1

54 scenarios were run.

HO-ST02, HO-ST07, HO-ST10, HO-DP03, HO-DP04, HO-DP17, HO-SM02, HO-SM03, HO-SM18, HO-RT02, HO-RT11, HO-RT14, HO-IS05, HO-IS06, HO-IS07, HO-DM03, HO-DM07, HO-DM13, HO-ST01, HO-ST13, HO-ST17, HO-DP01, HO-DP08, HO-DP15, HO-SM01, HO-SM06, HO-SM16, HO-RT01, HO-RT09, HO-RT17, HO-IS01, HO-IS02, HO-IS03, HO-DM01, HO-DM06, HO-DM16, HO-ST04, HO-ST08, HO-ST11, HO-DP06, HO-DP13, HO-DP20, HO-SM04, HO-SM05, HO-SM20, HO-RT03, HO-RT12, HO-RT16, HO-IS08, HO-IS09, HO-IS10, HO-DM04, HO-DM09, HO-DM15

label transcribed; unit scenarios; artifact `coral_pipeline/heldout_paper/physics/SELECTION.json`; sha256 `547e25948f6108e087ec015117d16db354c4b316c0a2c8c45cbb2065399630e2`; configuration: heldout_paper physics on the 54-scenario TL-B54 selection of heldout120; simulator tag tl-frozen-v2; 5 seeds per leg. n_selected 54. Pool 105 after 15 exclusions recorded in SELECTION.json excluded_from_pool.

Not run, from `SELECTION.json` `excluded_from_pool`:

- HO-IS04: base tree GEAR_R17: its parts are not on the simulated bench
- HO-IS11: environment_state: sim_tl returns not_simulable on non-clean legs
- HO-IS12: environment_state: sim_tl returns not_simulable on non-clean legs
- HO-IS13: environment_state: sim_tl returns not_simulable on non-clean legs
- HO-IS14: environment_state: sim_tl returns not_simulable on non-clean legs
- HO-IS15: environment_state: sim_tl returns not_simulable on non-clean legs
- HO-IS16: environment_state: sim_tl returns not_simulable on non-clean legs
- HO-IS17: environment_state: sim_tl returns not_simulable on non-clean legs
- HO-IS18: environment_state: sim_tl returns not_simulable on non-clean legs
- HO-IS19: environment_state: sim_tl returns not_simulable on non-clean legs
- HO-IS20: environment_state: sim_tl returns not_simulable on non-clean legs
- HO-RT05: null_effect on non-mating action 'change_tool': sim_tl does not realise it
- HO-RT06: null_effect on non-mating action 'change_tool': sim_tl does not realise it
- HO-RT08: null_effect on non-mating action 'pick_up': sim_tl does not realise it
- HO-SM17: base tree GEAR_R17: its parts are not on the simulated bench

Simulator tag: `tl-frozen-v2`.

label transcribed; unit git tag; artifact `coral_pipeline/heldout_paper/scripts/hp_lib.py`; sha256 `64435356e61189a1b68ca025d59d5e402851cd194f34a8e2cb07d5fdc19e3ea2`; configuration: physics_gear SIM_TAG. AUDIT.json records the freeze check as PASS..

Simulator commit: `54c58d925035144a13913cf6a5b295405cbc8953`. This is the `tl-frozen-v2` tag in `coral_pipeline/physics_gear`. `PHYSICS.json` does not record a commit.

label computed; unit git commit; artifact `coral_pipeline/physics_gear (git tag tl-frozen-v2)`; sha256 `not stated in PHYSICS.json`; configuration: tag object in the physics_gear checkout. PHYSICS.json does not store a commit.. Resolved by git rev-parse tl-frozen-v2 in coral_pipeline/physics_gear. The result file itself does not state the commit.

Open-loop runs. Seeds 0, 1, 2, 3, 4. 5 runs per condition.

| condition | recorded outcome |
| --- | --- |
| clean | 5 runs x 54 scenarios, all succeed 54 |
| faulted | 5 runs x 54 scenarios, all fail 54 |
| repaired | 5 runs x 44 scenarios that have a typed repair, all succeed 44 |

Rollout rows: 760. Capture runs per scenario: 1, seed 0, hash-neutral on 54 of 54.

Failed runs:

- faulted|logic|blocked (planted fault or part already fixed): 15
- faulted|logic|condition_failure: 230
- faulted|logic|not_held: 20
- faulted|logic|running_to_horizon: 5

label transcribed; unit runs; artifact `coral_pipeline/heldout_paper/step6/PHYSICS.json`; sha256 `be47f2bc7e0ed7d07525c3c452b193c4007277c9d20d62cf93304e108842e700`; configuration: heldout_paper physics on the 54-scenario TL-B54 selection of heldout120; simulator tag tl-frozen-v2; 5 seeds per leg.

Closed-loop successes per engine and per loop: **not stated**.

label transcribed; unit successes; artifact `coral_pipeline/heldout_paper/step6/PHYSICS.json`; sha256 `be47f2bc7e0ed7d07525c3c452b193c4007277c9d20d62cf93304e108842e700`; configuration: heldout_paper physics on the 54-scenario TL-B54 selection of heldout120; simulator tag tl-frozen-v2; 5 seeds per leg. Search: keys of step6/PHYSICS.json and heldout_paper/physics/SELECTION.json. No engine, closed-loop, or loop-success field. This physics study records open-loop legs.

Diagnosis agreement: same cause and same bucket 53 of 54. Same bucket 53 of 54. Physics buckets: {'CORRECT': 42, 'MULTIPLE': 7, 'UNKNOWN': 5}. Symbolic buckets: {'CORRECT': 43, 'MULTIPLE': 7, 'UNKNOWN': 4}.

Per line, same cause and same bucket: CHAIR 18/18, LAMP 18/18, GEAR 17/18.

label computed; unit scenarios; artifact `coral_pipeline/heldout_paper/step6/PHYSICS.json`; sha256 `be47f2bc7e0ed7d07525c3c452b193c4007277c9d20d62cf93304e108842e700`; configuration: heldout_paper physics on the 54-scenario TL-B54 selection of heldout120; simulator tag tl-frozen-v2; 5 seeds per leg physics capture re-diagnosed and re-scored with the step-1 scorer. Rows: line. Columns: same cause and same strict bucket. Per-line counts were computed from per_scenario physics_diagnosis vs symbolic_diagnosis. The 53/54 totals are stored in the file.

Repaired-round agreement: **not stated**.

label transcribed; unit rounds; artifact `coral_pipeline/heldout_paper/step6/PHYSICS.json`; sha256 `be47f2bc7e0ed7d07525c3c452b193c4007277c9d20d62cf93304e108842e700`; configuration: heldout_paper physics on the 54-scenario TL-B54 selection of heldout120; simulator tag tl-frozen-v2; 5 seeds per leg. No repaired-round agreement field. The repaired leg outcome is stored: all succeed on 44 of 44 scenarios that have a typed repair, 5 runs each. excluded_environment is empty.

Disagreements:

- HO-SM16: physics UNKNOWN (UNKNOWN); symbolic semantic:H8:BEHAVIOR_SUBSTITUTION_CANDIDATE (CORRECT) at bt:/1/1/1/2.

label transcribed; unit scenarios; artifact `coral_pipeline/heldout_paper/step6/PHYSICS.json`; sha256 `be47f2bc7e0ed7d07525c3c452b193c4007277c9d20d62cf93304e108842e700`; configuration: heldout_paper physics on the 54-scenario TL-B54 selection of heldout120; simulator tag tl-frozen-v2; 5 seeds per leg.

## E. Case scenarios

### E1

None of these 15 ids is a directory under heldout120/scenarios. None shares a content key with any heldout120 scenario. No artifact records a replacement id, so diagnosis and repair of a replacement are not stated.

| id | directory in heldout120 | family | fault type | subtype | base tree | line | unchanged | replacement id | diagnosis | repair |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DP009 | no | DEPENDENCY | missing_prerequisite_subtree | delete_prerequisite_subtree_change_tool | GEAR_R05 | GEAR | no | not stated | not stated | not stated |
| DP018 | no | DEPENDENCY | blocking_prerequisite | insert_blocking_precondition | CHAIR_R02 | CHAIR | no | not stated | not stated | not stated |
| ST017 | no | STRUCTURAL | inserted_condition | insert_condition_before_producer | CHAIR_R04 | CHAIR | no | not stated | not stated | not stated |
| ST018 | no | STRUCTURAL | inserted_condition | insert_condition_before_producer | GEAR_R13 | GEAR | no | not stated | not stated | not stated |
| ST019 | no | STRUCTURAL | inserted_condition | insert_condition_before_producer | GEAR_R16 | GEAR | no | not stated | not stated | not stated |
| ST020 | no | STRUCTURAL | inserted_condition | insert_condition_before_producer | LAMP_R05 | LAMP | no | not stated | not stated | not stated |
| DP001 | no | DEPENDENCY | missing_behavior | delete_producer_action | LAMP_R00 | LAMP | no | not stated | not stated | not stated |
| DM011 | no | DECORATOR_MEMORY | timeout_duration | decorator_parameter | LAMP_R00 | LAMP | no | not stated | not stated | not stated |
| DP007 | no | DEPENDENCY | missing_behavior | delete_producer_action | GEAR_R05 | GEAR | no | not stated | not stated | not stated |
| RT006 | no | RUNTIME | effect_realization | null_effect | GEAR_R07 | GEAR | no | not stated | not stated | not stated |
| SM006 | no | SEMANTIC | parameter_grounding | producer | GEAR_IR0 | GEAR | no | not stated | not stated | not stated |
| RT017 | no | RUNTIME | running_stall | action_never_completes | GEAR_IR0 | GEAR | no | not stated | not stated | not stated |
| RT018 | no | RUNTIME | running_stall | action_never_completes | GEAR_R00 | GEAR | no | not stated | not stated | not stated |
| RT019 | no | RUNTIME | running_stall | action_never_completes | CHAIR_R00 | CHAIR | no | not stated | not stated | not stated |
| IS003 | no | INITIAL_STATE | wrong_initial_hold | wrong_initial_hold_relation | CHAIR_R01 | CHAIR | no | not stated | not stated | not stated |

label computed; unit scenarios; artifact `coral_pipeline/btrace_outputs/closed_loop_120/scenarios/<id>/oracle.json`; sha256 `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a`; configuration: id lookup in heldout120/scenarios and content-key join. Rows: development scenario id. Columns: present, fault type, subtype, unchanged, replacement id.

label computed; unit shared content keys; artifact `coral_pipeline/btrace_outputs/heldout120/FREEZE_MANIFEST.json`; sha256 `7e4dc5883df57f2ee9c257a3ced66ce0acc5a2a0b47832ef8ef04ed8098f30c1`; configuration: same content key as A3, all 138 closed_loop_120 scenarios.

