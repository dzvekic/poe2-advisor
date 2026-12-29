-- poe2-advisor headless driver for Path of Building (PoE2).
-- Run with cwd = vendor/pob2/src. Reads one JSON request per line on stdin,
-- writes one JSON response per line on stdout, prefixed with SENTINEL so
-- PoB's own console output can be told apart.
local SENTINEL = "@@POE2ADV@@ "

dofile("HeadlessWrapper.lua")
local dkjson = require("dkjson")

local function reply(tbl)
	io.stdout:write(SENTINEL, dkjson.encode(tbl), "\n")
	io.stdout:flush()
end

local function numericOutput(output)
	local out = {}
	for k, v in pairs(output or {}) do
		if type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge then
			out[k] = v
		end
	end
	return out
end

local function summary()
	build.calcsTab:BuildOutput()
	runCallback("OnFrame")
	local mainSkill
	local group = build.skillsTab.socketGroupList[build.mainSocketGroup]
	if group then mainSkill = group.displayLabel end
	local nodes = {}
	for id, node in pairs(build.spec.allocNodes) do
		nodes[tostring(id)] = {
			name = node.dn,
			type = node.type,
			ascendancy = node.ascendancyName,
		}
	end
	return {
		className = build.spec.curClassName,
		nodes = nodes,
		ascendClassName = build.spec.curAscendClassName,
		level = build.characterLevel,
		mainSkill = mainSkill,
		socketGroups = #build.skillsTab.socketGroupList,
		output = numericOutput(build.calcsTab.mainOutput),
	}
end

local handlers = {}

function handlers.ping() return { pong = true, treeVersion = latestTreeVersion } end

function handlers.new_build()
	newBuild()
	return summary()
end

function handlers.load_xml(req)
	loadBuildFromXML(req.xml, req.name or "build")
	return summary()
end

-- req.json: the full /character/poe2/<name> response ({"character": {...}})
-- or just the inner character object.
function handlers.load_character_json(req)
	local decoded = dkjson.decode(req.json)
	if type(decoded) ~= "table" then error("invalid JSON") end
	local char = decoded.character or decoded
	if not char.equipment or not char.passives then
		error("character JSON lacks equipment or passives")
	end
	loadBuildFromJSON(dkjson.encode(char))
	build.importTab:GuessMainSocketGroup()
	return summary()
end

function handlers.calc() return summary() end

-- ---------------------------------------------------------------- full calc

local SKILL_FIELDS = {
	"AverageHit", "AverageDamage", "Speed", "HitChance", "CritChance", "CritMultiplier",
	"TotalDPS", "TotalDotDPS", "BleedDPS", "IgniteDPS", "PoisonDPS", "ImpaleDPS",
	"WithBleedDPS", "WithIgniteDPS", "WithPoisonDPS", "CullingDPS", "CombinedDPS",
	"ManaCost", "ManaPerSecondCost", "LifeCost", "Cooldown", "AreaOfEffectRadius",
	"AreaOfEffectMod", "AreaOfEffectRadiusSecondary", "AreaOfEffectRadiusTertiary",
}
local DEFENCE_FIELDS = {
	"Life", "LifeUnreserved", "LifeReserved", "EnergyShield", "Mana", "ManaUnreserved", "ManaReserved",
	"Spirit", "SpiritReserved", "SpiritUnreserved",
	"FireResist", "ColdResist", "LightningResist", "ChaosResist",
	"FireResistOverCap", "ColdResistOverCap", "LightningResistOverCap", "ChaosResistOverCap",
	"FireResistTotal", "ColdResistTotal", "LightningResistTotal", "ChaosResistTotal",
	"Armour", "Evasion", "DeflectionRating", "DeflectChance",
	"BlockChance", "BlockChanceOverCap", "SpellBlockChance",
	"TotalEHP", "PhysicalMaximumHitTaken", "FireMaximumHitTaken", "ColdMaximumHitTaken",
	"LightningMaximumHitTaken", "ChaosMaximumHitTaken",
	"LifeRegenRecovery", "ManaRegenRecovery", "EnergyShieldRegenRecovery",
	"LifeLeechGainRate", "LifeFlaskRecovery", "StunThreshold", "AilmentThreshold",
}
local ATTRIBUTE_FIELDS = { "Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt" }
local COLOR = { [1] = "Str", [2] = "Dex", [3] = "Int" }

local function pick(output, fields)
	local out = {}
	for _, k in ipairs(fields) do
		local v = output[k]
		if type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge then out[k] = v end
	end
	return out
end

local function groupName(group)
	if group.label and group.label ~= "" then return group.label end
	return group.displayLabel or "?"
end

local function supportsOf(gi, group)
	local list = {}
	for _, gem in ipairs(group.gemList) do
		local ge = gem.gemData and gem.gemData.grantedEffect
		if ge and ge.support then
			table.insert(list, {
				group = gi, skill = groupName(group), name = gem.nameSpec, level = gem.level,
				enabled = gem.enabled ~= false, color = COLOR[ge.color] or "None",
				family = gem.gemData.gemFamily,
			})
		end
	end
	return list
end

function handlers.calc_full()
	local origGroup = build.mainSocketGroup
	local skills, supports = {}, {}
	for gi, group in ipairs(build.skillsTab.socketGroupList) do
		for _, s in ipairs(supportsOf(gi, group)) do table.insert(supports, s) end
		if group.enabled ~= false and group.displaySkillList then
			local origActive = group.mainActiveSkill
			for ai, active in ipairs(group.displaySkillList) do
				build.mainSocketGroup = gi
				group.mainActiveSkill = ai
				build.calcsTab:BuildOutput()
				local ge = active.activeEffect and active.activeEffect.grantedEffect
				local entry = pick(build.calcsTab.mainOutput, SKILL_FIELDS)
				entry.group = gi
				entry.groupLabel = groupName(group)
				entry.skill = ge and ge.name or groupName(group)
				entry.source = group.source
				local ms = build.calcsTab.mainEnv and build.calcsTab.mainEnv.player.mainSkill
				-- PoB stores this as 1/true on skillData; skillFlags may be cleared after the pass
				entry.showAverage = (ms and ((ms.skillData and ms.skillData.showAverage)
					or (ms.skillFlags and ms.skillFlags.showAverage))) and true or false
				entry.weaponSets = { group.set1 == true, group.set2 == true, group.set3 == true }
				table.insert(skills, entry)
			end
			group.mainActiveSkill = origActive
		end
	end
	build.mainSocketGroup = origGroup
	local main = summary()
	local out = build.calcsTab.mainOutput
	local quests = {}
	for _, node in pairs(build.spec.allocNodes) do
		if node.isQuestReward then table.insert(quests, node.dn) end
	end
	table.sort(quests)
	return {
		className = main.className, ascendClassName = main.ascendClassName, level = main.level,
		mainSkill = main.mainSkill, mainGroup = origGroup,
		defence = pick(out, DEFENCE_FIELDS),
		attributes = pick(out, ATTRIBUTE_FIELDS),
		skills = skills, supports = supports,
		config = build.configTab.input, questRewards = quests,
	}
end

-- ---------------------------------------------------------------- what-if edits

local function findGroup(name)
	local want, idx = tostring(name):lower(), nil
	local base, n = want:match("^(.-)#(%d+)$")
	if base then want, idx = base, tonumber(n) end
	local hits = {}
	for gi, group in ipairs(build.skillsTab.socketGroupList) do
		local label = groupName(group):lower()
		local matched = label == want
		if not matched then
			for _, gem in ipairs(group.gemList) do
				local ge = gem.gemData and gem.gemData.grantedEffect
				if ge and not ge.support and (gem.nameSpec or ""):lower() == want then matched = true break end
			end
		end
		if matched then table.insert(hits, { gi, group }) end
	end
	if #hits == 0 then error("no skill named '" .. tostring(name) .. "'") end
	if #hits > 1 and not idx then error("'" .. name .. "' matches " .. #hits .. " groups; use '" .. name .. "#2' etc") end
	local h = hits[idx or 1] or error("no match #" .. tostring(idx))
	return h[2], h[1]
end

local function findGem(group, name)
	for i, gem in ipairs(group.gemList) do
		if (gem.nameSpec or ""):lower() == tostring(name):lower() then return gem, i end
	end
	error("no gem '" .. tostring(name) .. "' in " .. groupName(group))
end

local function newGem(name, level)
	return { nameSpec = name, level = level or 1, quality = 0, enabled = true,
		enableGlobal1 = true, enableGlobal2 = true, count = 1 }
end

local function reprocess(group)
	build.skillsTab:ProcessSocketGroup(group)
	for _, gem in ipairs(group.gemList) do
		if gem.errMsg then error(gem.errMsg) end
		if gem.nameSpec ~= "" and not gem.gemData and not gem.grantedEffect then
			error("unknown gem '" .. gem.nameSpec .. "'")
		end
	end
	build.buildFlag = true
	build.modFlag = true
end

local function findNode(ref)
	local id = tonumber(ref)
	if id then
		return build.spec.nodes[id] or error("no passive node with id " .. ref)
	end
	local want, hits = tostring(ref):lower(), {}
	for _, node in pairs(build.spec.nodes) do
		if (node.dn or ""):lower() == want then table.insert(hits, node) end
	end
	if #hits == 0 then error("no passive named '" .. tostring(ref) .. "'") end
	if #hits > 1 then
		table.sort(hits, function(a, b) return a.id < b.id end)
		local ids = {}
		for _, n in ipairs(hits) do table.insert(ids, n.id) end
		error("'" .. ref .. "' is ambiguous; use a node id: " .. table.concat(ids, ", "))
	end
	return hits[1]
end

local ops = {}

function ops.set_gem_level(c)
	local group = findGroup(c.skill)
	local gem = findGem(group, c.gem)
	gem.level = c.level
	reprocess(group)
	return groupName(group) .. ": " .. gem.nameSpec .. " level " .. gem.level
end

function ops.add_support(c)
	local group = findGroup(c.skill)
	table.insert(group.gemList, newGem(c.gem, c.level))
	reprocess(group)
	return groupName(group) .. ": + " .. c.gem
end

function ops.remove_gem(c)
	local group = findGroup(c.skill)
	local _, i = findGem(group, c.gem)
	table.remove(group.gemList, i)
	reprocess(group)
	return groupName(group) .. ": - " .. c.gem
end

function ops.swap_support(c)
	local group = findGroup(c.skill)
	local gem, i = findGem(group, c.from)
	group.gemList[i] = newGem(c.to, c.level or gem.level)
	reprocess(group)
	return groupName(group) .. ": " .. c.from .. " -> " .. c.to
end

function ops.toggle_gem(c)
	local group = findGroup(c.skill)
	local gem = findGem(group, c.gem)
	gem.enabled = c.enabled ~= false
	reprocess(group)
	return groupName(group) .. ": " .. gem.nameSpec .. (gem.enabled and " on" or " off")
end

function ops.alloc_node(c)
	local node = findNode(c.node)
	if node.alloc then error((node.dn or c.node) .. " is already allocated") end
	if not node.path then error((node.dn or c.node) .. " is not reachable from the current tree") end
	local cost = #node.path
	build.spec:AllocNode(node)
	build.spec:AddUndoState()
	build.buildFlag = true
	return "allocated " .. (node.dn or "?") .. " (" .. node.id .. "), path of " .. cost .. " points"
end

function ops.dealloc_node(c)
	local node = findNode(c.node)
	if not node.alloc then error((node.dn or c.node) .. " is not allocated") end
	local removed = #node.depends
	build.spec:DeallocNode(node)
	build.spec:AddUndoState()
	build.buildFlag = true
	return "deallocated " .. (node.dn or "?") .. " and " .. (removed - 1) .. " dependent nodes"
end

function ops.set_item(c)
	local slot = build.itemsTab.slots[c.slot] or error("no item slot '" .. tostring(c.slot) .. "'")
	local item = new("Item"):Item(c.text)
	if not item.base then error("could not parse item text") end
	build.itemsTab:AddItem(item, true)
	slot:SetSelItemId(item.id)
	build.itemsTab:PopulateSlots()
	build.buildFlag = true
	return c.slot .. " <- " .. (item.name or "?")
end

function ops.set_config(c)
	local cfg = build.configTab
	if cfg.input[c.var] == nil and cfg.placeholder[c.var] == nil then
		-- accept any var PoB knows from its option list
		local known = false
		for _, opt in ipairs(require("Modules.ConfigOptions")) do if opt.var == c.var then known = true break end end
		if not known then error("unknown config option '" .. tostring(c.var) .. "'") end
	end
	cfg.input[c.var] = c.value
	cfg:BuildModList()
	build.buildFlag = true
	return "config " .. c.var .. " = " .. tostring(c.value)
end

function ops.main_skill(c)
	local _, gi = findGroup(c.skill)
	build.mainSocketGroup = gi
	return "main skill -> " .. groupName(build.skillsTab.socketGroupList[gi])
end

function handlers.apply(req)
	local notes = {}
	for _, change in ipairs(req.changes or {}) do
		local op = ops[change.op] or error("unknown change op '" .. tostring(change.op) .. "'")
		table.insert(notes, op(change))
	end
	runCallback("OnFrame")
	return { applied = notes }
end

-- Supports PoB itself would allow on a skill (calcLib.canGrantedEffectSupportActiveSkill).
function handlers.supports_for(req)
	runCallback("OnFrame")
	local group, gi = findGroup(req.skill)
	local active
	for _, a in ipairs(group.displaySkillList or {}) do
		local ge = a.activeEffect and a.activeEffect.grantedEffect
		if ge and (ge.name or ""):lower() == tostring(req.skill):lower() then active = a break end
	end
	active = active or (group.displaySkillList or {})[1]
	if not active then error("'" .. tostring(req.skill) .. "' has no active skill to support (disabled?)") end
	local have = {}
	for _, gem in ipairs(group.gemList) do
		if gem.gemData then have[gem.gemData.name] = true end
	end
	local out, seen = {}, {}
	for _, gemData in pairs(data.gems) do
		local ge = gemData.grantedEffect
		if ge and ge.support and not seen[gemData.name] and not ge.hidden
			and calcLib.canGrantedEffectSupportActiveSkill(ge, active) then
			seen[gemData.name] = true
			table.insert(out, { name = gemData.name, family = gemData.gemFamily, tier = gemData.Tier,
				color = COLOR[ge.color] or "None", socketed = have[gemData.name] or false })
		end
	end
	table.sort(out, function(a, b) return a.name < b.name end)
	return { group = gi, groupLabel = groupName(group),
		skill = active.activeEffect.grantedEffect.name, supports = out }
end

-- Score supports on one skill without reloading: each candidate is added (or swapped in),
-- the skill is calculated as main skill, then the group is restored.
local function scoreSkill(gi, skillName)
	local group = build.skillsTab.socketGroupList[gi]
	local origMain, origActive = build.mainSocketGroup, group.mainActiveSkill
	build.mainSocketGroup = gi
	for ai, a in ipairs(group.displaySkillList or {}) do
		local ge = a.activeEffect and a.activeEffect.grantedEffect
		if ge and ge.name == skillName then group.mainActiveSkill = ai end
	end
	build.calcsTab:BuildOutput()
	local out = build.calcsTab.mainOutput
	local entry = pick(out, SKILL_FIELDS)
	local ms = build.calcsTab.mainEnv and build.calcsTab.mainEnv.player.mainSkill
	entry.showAverage = (ms and ((ms.skillData and ms.skillData.showAverage)
		or (ms.skillFlags and ms.skillFlags.showAverage))) and true or false
	entry.SpiritUnreserved = out.SpiritUnreserved
	entry.Life = out.Life
	entry.TotalEHP = out.TotalEHP
	build.mainSocketGroup, group.mainActiveSkill = origMain, origActive
	return entry
end

function handlers.rank_supports(req)
	runCallback("OnFrame")
	local group, gi = findGroup(req.skill)
	local base = scoreSkill(gi, req.skillName)
	local results = {}
	for _, cand in ipairs(req.candidates) do
		local saved = {}
		for i, g in ipairs(group.gemList) do saved[i] = g end
		local ok, res = pcall(function()
			if cand.replace then
				local _, i = findGem(group, cand.replace)
				if cand.name then group.gemList[i] = newGem(cand.name, cand.level)
				else table.remove(group.gemList, i) end
			else
				table.insert(group.gemList, newGem(cand.name, cand.level))
			end
			reprocess(group)
			runCallback("OnFrame")
			return scoreSkill(gi, req.skillName)
		end)
		group.gemList = saved
		reprocess(group)
		runCallback("OnFrame")
		table.insert(results, { name = cand.name, replace = cand.replace,
			ok = ok, stats = ok and res or nil, error = (not ok) and tostring(res):gsub("^[^:]*%.lua:%d+: ", "") or nil })
	end
	return { base = base, results = results }
end

-- ---------------------------------------------------------------- passive tree

local function setSpecNodes(ids, attribute)
	local spec = build.spec
	for _, id in ipairs(ids) do
		local node = spec.nodes[id] or error("no passive node with id " .. tostring(id))
		if not node.alloc then
			if node.isAttribute then
				for i, option in ipairs(node.options) do
					if option.dn == attribute then spec.attributeIndex = i end
				end
			end
			if not node.path then error((node.dn or id) .. " is not reachable") end
			spec:AllocNode(node)
		end
	end
	spec:AddUndoState()
	build.buildFlag = true
	runCallback("OnFrame")
end

-- Attribute travel nodes have no stats until an attribute is picked; score them as `attribute`.
local attributeNodes = {}
local function withAttribute(node, attribute)
	if not node.isAttribute then return node end
	local key = node.id .. attribute
	if not attributeNodes[key] then
		local copy = copyTableSafe(build.spec.tree.nodes[node.id], true, true)
		for _, option in ipairs(copy.options) do
			if option.dn == attribute then build.spec:ReplaceNode(copy, option) end
		end
		build.spec.tree:ProcessStats(copy)
		copy.allocMode = 0
		attributeNodes[key] = copy
	end
	return attributeNodes[key]
end

-- Everything about the tree that only changes with a patch (PoB data) or the class.
function handlers.tree_index(req)
	local nodes = {}
	for id, node in pairs(build.spec.nodes) do
		if node.type ~= "OnlyImage" and node.type ~= "Mastery" and not node.ascendancyName and not node.isQuestReward then
			local view = withAttribute(node, req.attribute)
			local links, needs = {}, nil
			for _, other in ipairs(node.linked) do table.insert(links, other.id) end
			if node.unlockConstraint then needs = node.unlockConstraint.nodes end
			table.insert(nodes, {
				id = id, name = view.dn, type = node.type, stats = view.sd, links = links, needs = needs,
				modKey = view.modKey, isAttribute = node.isAttribute and true or nil,
				unmodelled = (view.unknown or view.extra) and true or nil,
			})
		end
	end
	return { treeVersion = latestTreeVersion, nodes = nodes }
end

-- What the loaded build contributes: its class, allocated nodes and radius jewels.
function handlers.tree_state()
	build.calcsTab:BuildOutput()
	local allocated, weaponSet = {}, {}
	for id, node in pairs(build.spec.allocNodes) do
		table.insert((node.allocMode or 0) == 0 and allocated or weaponSet, id)
	end
	return {
		className = build.spec.curClassName, ascendancy = build.spec.curAscendClassName,
		level = build.characterLevel, allocated = allocated, weaponSet = weaponSet,
		radiusJewels = #build.calcsTab.mainEnv.radiusJewelList,
	}
end

-- Character facts a PoB export doesn't carry: config and quest reward choices.
function handlers.tree_setup(req)
	for _, c in ipairs(req.config or {}) do ops.set_config(c) end
	for _, quest in ipairs(req.quests or {}) do
		setSpecNodes({ quest.node }, "Strength")
		if quest.option then
			local options = build.spec.tree.nodes[quest.node].options or {}
			local option = options[quest.option] or error("quest node " .. quest.node .. " has no option " .. quest.option)
			if not build.spec:SwitchVariantNode(quest.node, option.effectId) then
				error("could not choose option " .. quest.option .. " on quest node " .. quest.node)
			end
		end
	end
	build.buildFlag = true
	runCallback("OnFrame")
	return { ok = true }
end

local TREE_DEFENCE = { "Life", "Armour", "TotalEHP", "BlockChance", "PhysicalMaximumHitTaken",
	"FireMaximumHitTaken", "ColdMaximumHitTaken", "LightningMaximumHitTaken", "ChaosMaximumHitTaken" }

-- Make one skill setup the calculated one: config, gems on/off, main skill, stat set.
local function selectScenario(sc)
	for _, c in ipairs(sc.config or {}) do ops.set_config(c) end
	for _, group in ipairs(build.skillsTab.socketGroupList) do
		for _, gem in ipairs(group.gemList) do
			for _, t in ipairs(sc.gems or {}) do
				if (gem.nameSpec or ""):lower() == t.name:lower() then
					gem.enabled = t.enabled
					reprocess(group)
				end
			end
		end
	end
	local group, gi = findGroup(sc.skill)
	local gem = findGem(group, sc.skill)
	if sc.statSet then
		gem.statSet[gem.skillId] = sc.statSet
		gem.statSetCalcs = gem.statSetCalcs or {}
		gem.statSetCalcs[gem.skillId] = sc.statSet
	end
	build.mainSocketGroup = gi
	group.mainActiveSkill = 1
	build.modFlag = true
	build.buildFlag = true
	runCallback("OnFrame")
	build.calcsTab:BuildOutput()
end

-- Score sets of extra nodes without touching the tree. req.sets = { {id, ...}, ... }; one row per set
-- and scenario: { TotalDPS, Speed }, plus the defence fields for the first scenario. TotalDPS is used because
-- it includes aftershocks; AverageDamage doesn't.
function handlers.tree_eval(req)
	local damage, defence = {}, {}
	for si, sc in ipairs(req.scenarios) do
		selectScenario(sc)
		local calcFunc = build.calcsTab:GetMiscCalculator()
		local rows = {}
		for i, set in ipairs(req.sets) do
			local add = {}
			for _, id in ipairs(set) do
				local node = build.spec.nodes[id] or error("no passive node with id " .. tostring(id))
				if not node.alloc then add[withAttribute(node, req.attribute)] = true end
			end
			local out = calcFunc({ addNodes = add }, false, nil, si > 1)
			rows[i] = { out.TotalDPS or 0, out.Speed or 0 }
			if si == 1 then defence[i] = pick(out, TREE_DEFENCE) end
		end
		damage[si] = rows
	end
	return { damage = damage, defence = defence }
end

-- Really allocate nodes (used to check tree_eval against PoB's own allocation).
function handlers.tree_alloc(req)
	setSpecNodes(req.nodes, req.attribute)
	return { ok = true }
end

-- PoB's own distance to every node, to check the saved index's routes.
function handlers.tree_distances()
	local out = {}
	for id, node in pairs(build.spec.nodes) do
		if node.path and node.pathDist and node.pathDist < 1000 then out[tostring(id)] = node.pathDist end
	end
	return out
end

function handlers.save_xml()
	return { xml = build:SaveDB("code") }
end

for line in io.stdin:lines() do
	if line ~= "" then
		local req, _, err = dkjson.decode(line)
		if not req then
			reply({ ok = false, error = "bad request: " .. tostring(err) })
		else
			local handler = handlers[req.cmd]
			if not handler then
				reply({ id = req.id, ok = false, error = "unknown cmd " .. tostring(req.cmd) })
			else
				local ok, res = xpcall(function() return handler(req) end, function(e)
					-- first line for users, traceback kept for debugging
					return { msg = tostring(e):gsub("^[^:]*%.lua:%d+: ", ""), trace = debug.traceback() }
				end)
				if ok then
					reply({ id = req.id, ok = true, result = res })
				else
					reply({ id = req.id, ok = false, error = res.msg, trace = res.trace })
				end
			end
		end
	end
end
