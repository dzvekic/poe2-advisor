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
				local ok, res = xpcall(function() return handler(req) end, debug.traceback)
				if ok then
					reply({ id = req.id, ok = true, result = res })
				else
					reply({ id = req.id, ok = false, error = tostring(res) })
				end
			end
		end
	end
end
