-- Export Path of Building (PoE2) game data to JSON for the offline knowledge base.
-- Run with cwd = vendor/pob2/src; output directory in env KB_OUT.
-- Everything is read from PoB's already-loaded data, so values match what the
-- calc engine uses.

dofile("HeadlessWrapper.lua")
local dkjson = require("dkjson")

local OUT = os.getenv("KB_OUT") or error("KB_OUT not set")

local function write(name, tbl)
	local f = assert(io.open(OUT .. "/" .. name, "w"))
	f:write(dkjson.encode(tbl, { indent = false }))
	f:close()
	print("@@EXPORT " .. name)
end

local function sortedKeys(t)
	local keys = {}
	for k in pairs(t or {}) do table.insert(keys, k) end
	table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
	return keys
end

local function list(t)
	local out = {}
	for _, k in ipairs(sortedKeys(t)) do if t[k] then table.insert(out, k) end end
	return out
end

local function clean(v)
	if type(v) == "number" then
		if v ~= v or v == math.huge or v == -math.huge then return nil end
		return v
	end
	return v
end

-- ---------------------------------------------------------------- skill types
-- Some ids have aliases (Damage = Hit = 7); show them all, e.g. "Damage/Hit"
local skillTypeName = {}
do
	local byId = {}
	for name, id in pairs(SkillType) do
		byId[id] = byId[id] or {}
		table.insert(byId[id], name)
	end
	for id, names in pairs(byId) do
		table.sort(names)
		skillTypeName[id] = table.concat(names, "/")
	end
end

local function typeNames(t)
	local out = {}
	for k, v in pairs(t or {}) do
		-- both { [SkillType.X] = true } and { SkillType.X, ... } (with "AND"/"OR" tokens) appear
		if type(k) == "number" and v == true then
			table.insert(out, skillTypeName[k] or tostring(k))
		elseif type(v) == "number" then
			table.insert(out, skillTypeName[v] or tostring(v))
		elseif type(v) == "string" then
			table.insert(out, v)
		end
	end
	table.sort(out)
	return out
end

local function typeExpr(t)
	-- keep order for expressions that use AND/OR/NOT tokens
	local out = {}
	for _, v in ipairs(t or {}) do
		table.insert(out, type(v) == "number" and (skillTypeName[v] or tostring(v)) or tostring(v))
	end
	return out
end

-- ---------------------------------------------------------------- gems
local describe = data.describeStats

local function levelStats(grantedEffect, statSet, level)
	local ok, stats = pcall(calcLib.buildSkillInstanceStats, { level = level, quality = 0 }, grantedEffect, statSet)
	if not ok then return {}, {} end
	local lines = {}
	local okd, desc = pcall(describe, stats, statSet.statDescriptionScope or "skill_stat_descriptions")
	if okd and desc then
		for _, line in ipairs(desc) do if line then table.insert(lines, line) end end
	end
	local plain = {}
	for k, v in pairs(stats) do
		if type(v) == "number" then plain[k] = clean(v) end
	end
	return plain, lines
end

local function exportEffect(ge, maxLevel)
	if not ge then return nil end
	local levels = {}
	for _, lvl in ipairs(sortedKeys(ge.levels)) do
		local l = ge.levels[lvl]
		levels[tostring(lvl)] = {
			levelRequirement = l.levelRequirement,
			cost = l.cost,
			manaMultiplier = l.manaMultiplier,
			spiritReservationFlat = l.spiritReservationFlat,
			reservationMultiplier = l.reservationMultiplier,
			baseMultiplier = l.baseMultiplier,
			damageEffectiveness = l.damageEffectiveness,
			critChance = l.critChance,
			cooldown = l.cooldown,
			storedUses = l.storedUses,
			attackSpeedMultiplier = l.attackSpeedMultiplier,
		}
	end
	local statSets = {}
	for i, ss in ipairs(ge.statSets or {}) do
		local perLevel = {}
		local wanted = { 1, maxLevel }
		if maxLevel and maxLevel > 1 then
			for lvl = 1, maxLevel do wanted[#wanted + 1] = lvl end
		end
		local seen = {}
		for _, lvl in ipairs(wanted) do
			if lvl and not seen[lvl] and ge.levels[lvl] then
				seen[lvl] = true
				local stats, lines = levelStats(ge, ss, lvl)
				perLevel[tostring(lvl)] = { stats = stats, text = lines }
			end
		end
		local constants = {}
		for _, c in ipairs(ss.constantStats or {}) do constants[c[1]] = clean(c[2]) end
		statSets[i] = {
			label = ss.label,
			baseFlags = list(ss.baseFlags),
			constantStats = constants,
			flags = ss.stats,
			levels = perLevel,
		}
	end
	return {
		id = ge.id,
		name = ge.name,
		description = ge.description,
		support = ge.support == true,
		color = ({ "Str", "Dex", "Int" })[ge.color] or "None",
		castTime = ge.castTime,
		skillTypes = typeNames(ge.skillTypes),
		weaponTypes = list(ge.weaponTypes),
		requireSkillTypes = typeExpr(ge.requireSkillTypes),
		addSkillTypes = typeNames(ge.addSkillTypes),
		excludeSkillTypes = typeExpr(ge.excludeSkillTypes),
		isTrigger = ge.isTrigger,
		ignoreMinionTypes = ge.ignoreMinionTypes,
		qualityStats = ge.qualityStats,
		levels = levels,
		statSets = statSets,
	}
end

local gems = {}
for _, id in ipairs(sortedKeys(data.gems)) do
	local g = data.gems[id]
	local maxLevel = g.naturalMaxLevel or 20
	table.insert(gems, {
		id = id,
		name = g.name,
		gameId = g.gameId,
		gemType = g.gemType,
		tags = list(g.tags),
		tagString = g.tagString,
		gemFamily = g.gemFamily,
		tier = g.Tier,
		reqStr = g.reqStr, reqDex = g.reqDex, reqInt = g.reqInt,
		naturalMaxLevel = g.naturalMaxLevel,
		weaponRequirements = g.weaponRequirements,
		grantedEffect = exportEffect(g.grantedEffect, maxLevel),
		secondaryEffect = g.secondaryGrantedEffect and exportEffect(g.secondaryGrantedEffect, maxLevel) or nil,
	})
end
write("gems.json", gems)

-- ---------------------------------------------------------------- uniques
while main.uniqueDB.loading do runCallback("OnFrame") end
local uniques = {}
for _, name in ipairs(sortedKeys(main.uniqueDB.list)) do
	local it = main.uniqueDB.list[name]
	local mods = {}
	for _, m in ipairs(it.explicitModLines or {}) do table.insert(mods, m.line) end
	local implicits = {}
	for _, m in ipairs(it.implicitModLines or {}) do table.insert(implicits, m.line) end
	table.insert(uniques, {
		name = it.title or it.name, base = it.baseName, type = it.type,
		levelReq = it.requirements and it.requirements.level,
		implicits = implicits, mods = mods,
		variants = it.variantList,
		raw = it.raw,
	})
end
write("uniques.json", uniques)

-- ---------------------------------------------------------------- bases
local bases = {}
for _, name in ipairs(sortedKeys(data.itemBases)) do
	local b = data.itemBases[name]
	table.insert(bases, {
		id = name, name = b.name or name, type = b.type, subType = b.subType, tags = list(b.tags),
		implicit = b.implicit, req = b.req, socketLimit = b.socketLimit,
		armour = b.armour, weapon = b.weapon, flask = b.flask, charm = b.charm,
		spirit = b.spirit, hidden = b.hidden,
	})
end
write("bases.json", bases)

-- ---------------------------------------------------------------- mods
local mods = {}
for _, family in ipairs(sortedKeys(data.itemMods)) do
	local fam = data.itemMods[family]
	if type(fam) == "table" then
		for _, id in ipairs(sortedKeys(fam)) do
			local m = fam[id]
			if type(m) == "table" then
				local lines = {}
				for _, line in ipairs(m) do if type(line) == "string" then table.insert(lines, line) end end
				table.insert(mods, {
					family = family, id = id, type = m.type, affix = m.affix, level = m.level,
					group = m.group, tags = m.modTags, weightKey = m.weightKey, weightVal = m.weightVal,
					lines = lines,
				})
			end
		end
	end
end
write("mods.json", mods)

-- ---------------------------------------------------------------- passive tree
local tree = main:LoadTree(latestTreeVersion)
local nodes = {}
for _, id in ipairs(sortedKeys(tree.nodes)) do
	local n = tree.nodes[id]
	local kind = n.type
	local out, inn = {}, {}
	for _, o in ipairs(n.linkedId or {}) do table.insert(out, o) end
	local options
	if n.options then
		options = {}
		for _, o in ipairs(n.options) do table.insert(options, { name = o.dn, stats = o.sd }) end
	end
	table.insert(nodes, {
		id = n.id, name = n.dn, type = kind, stats = n.sd,
		isNotable = n.isNotable == true or kind == "Notable",
		isKeystone = n.isKeystone == true or kind == "Keystone",
		isJewelSocket = n.isJewelSocket == true,
		isAttribute = n.isAttribute == true,
		ascendancy = n.ascendancyName,
		x = clean(n.x), y = clean(n.y),
		connections = out,
		options = options,
		reminder = n.reminderText,
	})
end
write("tree.json", { version = latestTreeVersion, nodes = nodes })
print("@@DONE")
