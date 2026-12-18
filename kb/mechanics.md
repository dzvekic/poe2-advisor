# PoE2 mechanics that trip builds up

Each note says how it was checked. **PoB** = read in PathOfBuilding-PoE2 code/data (`vendor/pob2/src`, commit in `kb/data/VERSION.json`); PoB models the game but can lag a patch. **External** = a third-party guide, not verified in PoB. **Unverified** = plausible, not confirmed; test in game before relying on it.

## Support capacity: 1 support per 5 of its attribute
- **External.** "For every 5 of each attribute, a character is able to equip a single corresponding Support Gem" (mobalytics.gg/poe-2/guides/attributes, updated 2026-09-22).
- PoB does **not** model it: `Modules/CalcTools.lua` `calcLib.getGemStatRequirement` returns 0 for supports. `poe2 calc` applies the rule itself using each support's colour (`grantedEffect.color`: 1 Str, 2 Dex, 3 Int).
- In-game check: try socketing one more support of a colour that `calc` says is full.

## One support per family on a skill
- **PoB.** `Modules/CalcSetup.lua` (~line 598): if two supports share a `gemFamily`, the later one supersedes the earlier; same gem id keeps the higher level/quality. Families are in `Data/Gems.lua` (`gemFamily`), e.g. Magnified Area I/II share "Increased Area of Effect", Fist of War I-III share "Fist of War".
- Cards show the family; `poe2 whatif` reflects the supersede.

## "Skills you use yourself" supports and triggered skills
- **PoB.** Supports such as Momentum and Fist of War list `excludeSkillTypes = { UsedByProxy, Triggered, Persistent }` (`Data/Skills/sup_*.lua`), so triggered or persistent skills (e.g. Heralds) can't take them.
- Ancestral Boost from Fist of War / Ancestral Empowerment is skipped for skills with `OtherThingUsesSkill` or `Vaal` (`Modules/CalcOffence.lua` ~line 3857).

## Ancestral Empowerment (Titan) and Fist of War overlap
- **PoB.** Ancestral Empowerment boosts every second Slam you use yourself = 50% uptime. With Fist of War also present, PoB adds Fist of War's uptime to 50% and **caps the total at 100%**, then applies one Ancestral Boost multiplier (`calcCombinedAncestralBoost`, `Modules/CalcOffence.lua` ~line 3548). They overlap; they don't multiply.
- Practical: at fast slam speeds Fist of War adds little on top of Empowerment. Check with `poe2 whatif <build> "remove <slam>: Fist of War II"`.

## Conditional supports read as zero in PoB
- **PoB.** Momentum's 40% more damage needs the `Moved2m` condition (`Data/Skills/sup_dex.lua` statMap). It is off in PoB's default config, so `calc`/`whatif` show no gain until it's enabled. Same pattern for other condition-gated supports: check the statMap before calling one useless.

## "Hit" supports on non-hitting skills
- **PoB.** Many supports `requireSkillTypes = { Hit }` (Momentum, Embitter). In PoB data `Hit` and `Damage` are the same SkillType id (7), so cards show "Damage/Hit". A skill without that type (e.g. pure buffs, Heralds' `Persistent` part) can't be supported by them.

## Embitter: gained damage becomes cold only
- **PoB.** Embitter (Int support) adds the flag `DamageGainIsOnlyCold` (`all_damage_gained_as_cold_instead`): every "gain X as extra" source on the supported skill is treated as extra **cold** instead (`Data/Skills/sup_int.lua`). It anti-synergises with gain-as-extra fire/lightning sources you were relying on for their own element (ignite/shock).

## Herald of Ash ignite from overkill
- **PoB.** Ignites nearby enemies when overkill damage is at least 20% of the enemy's maximum Life (`herald_of_ash_overkill_threshold_%` = 20, `Data/Skills/act_str.lua`). PoB shows 0 DPS for it as a main skill.
- **Unverified:** which of your ignite modifiers scale the explosion ignite. Test in game before investing.

## Cooldown-gated vs always-on supports
- **PoB.** Fist of War: "no more than once every 4 seconds" (I) and uptime = min(time per attack / cooldown, 1). Momentum has no cooldown but needs 2 m of movement per use. `calc` values both through PoB's uptime maths.

## Weapon-set passive points apply only to their set
- **PoB.** Nodes allocated to a weapon set (API `passives.specialisations.set1..3`) get a `WeaponSet<n>` condition and only apply when that set is active (`Modules/CalcSetup.lua` ~line 360, `env.weaponSet`). `calc` reports each skill's weapon sets; a skill used on set 2 doesn't get set-1 points.

## Resistance cap, penalty and overcap
- **PoB.** Max resist = `base_maximum_all_resistances_%` (75) per element (`Modules/CalcSetup.lua` line 27). The campaign penalty is a config list: Act 1 0%, Act 2 -10% ... Act 6 -50%, Endgame -60% (default) (`Modules/ConfigOptions.lua` `resistancePenalty`). Overcap is reported as `*ResistOverCap`.
- PoB's default is the endgame penalty: a campaign character must set the act (`poe2 apply <build> "config resistancePenalty = -20"`).

## Armour vs elemental hits
- **PoB.** Armour applies to physical hits. For other damage types it applies only through `ArmourAppliesTo<Type>DamageTaken` mods (`Modules/CalcDefence.lua` ~line 394, default 0). Don't count armour against elemental hits without such a mod.

## Spirit
- **PoB.** Spirit sources include quest rewards set in PoB config: King in the Mists (Act 1, +30), Ignagduk (Act 3, +30), Lythara (Interlude 3, +40) (`Data/QuestRewards.lua`). PoB's default config has none; an over-reserved Spirit warning on a campaign character often means the config is missing them.

## Aftershocks are not in PoB's DPS
Aftershock chance (Aftershock supports, Earthbreaker, Stampede quality) does not appear anywhere in PoB2's calc modules (`grep -i aftershock vendor/pob2/src/Modules` finds nothing, PoB commit as of 2026-12-18), so `calc`, `whatif` and `best-support` show 0 for them. Their real value is extra slam hits: **estimate** expected extra damage ~= aftershock chance x the slam's hit, area permitting. Source: PoB-verified absence; magnitude unverified. In-game check: watch for the repeat slam and compare clear time with and without the support.

## Resource-consuming supports (Ambrosia)
Ambrosia consumes Mana Flask charges per use for extra damage. PoB scores it as if the charges are available every use; in practice a fast-attacking skill runs the flask dry. Source: gem text in KB; sustain unverified. Treat `best-support` gains for it as an upper bound.

## Stampede clear: what PoB does and doesn't see
- **PoB.** Stampede has three parts: Footsteps (base radius 1.2 m, create Jagged Ground), Slam (3.2 m) and Explosion (Jagged Ground within 3.2 m of the slam and of each exploded patch, so explosions chain along the path). `calc` reports `area_mod`, `aoe_radius` (footsteps) and `aoe_radius_secondary` (slam). Increased area raises all of them.
- **PoB.** Quality gives `slam_aftershock_chance_%` 1 per 1% (KB `poe2 kb gem Stampede`). Aftershock chance and the aftershock cascade aren't in PoB's damage (see the Aftershocks note above).
- **Not modelled.** Run speed is "affected by movement speed instead of attack speed" (gem text). PoB's Stampede uses/sec doesn't change with movement speed (tested 2026-12-18: 15% -> 30% MS boots gave no delta). Treat movement speed as clear speed, **estimate** proportional to (1 + MS).
- **Fixed 2026-12-18.** PoB still times Stampede (and Stomping Ground shockwaves, which fire per footstep) with attack speed, so a per-second number was wrong: attack speed raised it. `calc` now reports these as **damage per use only** (`speed_from_movement: true`, no DPS). Compare Stampede by per-use damage, never by "DPS".

## Multi-part skills: every stat set is reported
- **PoB.** Many gems have several stat sets (`statSets` in `Data/Skills/*.lua`), and PoB's output covers only the selected one. Before 2026-12-18 `calc` showed set 1 only, which for Stampede is Footsteps (not the Slam) and for Rolling Slam is a container set marked `base_deal_no_damage`. `calc` now lists each set as `Skill [Set]` (e.g. `Stampede [Slam]`, `Rolling Slam [Second Slam]`) and skips sets that deal no damage.
- Rolling Slam has no movement-speed line in its gem text, so it's an ordinary attack timed by attack speed: per use = First Slam + Second Slam.
- **Not modelled.** Herald of Ash's overkill explosion area (Magnified Area on Herald reads 0 in `whatif`).
