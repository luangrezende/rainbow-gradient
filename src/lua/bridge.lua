-- Ponte EmuHawk <-> rainbow_gradient (protocolo em src/rainbow_gradient/bridge/protocol.py).
-- Só controla a porta do jogador da IA; as outras portas ficam com quem as estiver usando.
-- Se o Python não responder dentro do timeout, o frame anda com o controle da IA neutro: nunca repete a última ação.

local PROTO = 1
-- Mesma ordem de BUTTON_LAYOUTS em protocol.py: o bit i da máscara é o botão i.
local LAYOUTS = {
  N64 = { "A", "B", "Z", "R", "L", "Start", "DPad U", "DPad D", "DPad L", "DPad R",
          "C Up", "C Down", "C Left", "C Right" },
  SNES = { "Up", "Down", "Left", "Right", "B", "A", "Y", "X", "L", "R", "Select", "Start" },
}
local SYSTEM = emu.getsystemid()
local BUTTONS = LAYOUTS[SYSTEM] or LAYOUTS.N64
local HAS_STICK = SYSTEM == "N64"

local function cfg(key, default)
  local v = userdata.get(key)
  if v == nil then return default end
  return v
end

local player = tonumber(cfg("player", 2))
local timeout_ms = tonumber(cfg("timeout_ms", 5000))
local running = true
-- Só o preparo de savestates (menus que pedem confirmação dos dois controles) liga isto; jogo e treino não.
local ports = { player }
local setup_ports = cfg("setup_ports", nil)
if setup_ports ~= nil then
  ports = {}
  for p in string.gmatch(tostring(setup_ports), "%d+") do ports[#ports + 1] = tonumber(p) end
end

-- Com o argumento controller, joypad.set/setanalog percorrem só os botões daquela porta; sem ele, percorrem
-- os de todas as portas e mexeriam nas sobrescritas do P1.
local function apply(mask, x, y)
  local t = {}
  for i, name in ipairs(BUTTONS) do
    t[name] = (math.floor(mask / 2 ^ (i - 1)) % 2) == 1
  end
  for _, port in ipairs(ports) do
    joypad.set(t, port)
    if HAS_STICK then
      joypad.setanalog({ ["X Axis"] = x, ["Y Axis"] = y }, port)
    end
  end
end

local function release()
  apply(0, 0, 0)
end

local function read_input(port)
  local p = "P" .. port .. " "
  local state = joypad.get()
  local mask = 0
  for i, name in ipairs(BUTTONS) do
    if state[p .. name] then mask = mask + 2 ^ (i - 1) end
  end
  local x = math.floor(tonumber(state[p .. "X Axis"]) or 0)
  local y = math.floor(tonumber(state[p .. "Y Axis"]) or 0)
  return math.floor(mask), x, y
end

local function shot()
  return comm.mmfScreenshot()
end

local function lagged()
  if emu.islagged() then return 1 end
  return 0
end

local function send(msg)
  comm.socketServerSend(msg)
end

local READERS = {
  u8 = function(a, d) return memory.read_u8(a, d) end,
  u16 = function(a, d) return memory.read_u16_be(a, d) end,
  s16 = function(a, d) return memory.read_s16_be(a, d) end,
  u32 = function(a, d) return memory.read_u32_be(a, d) end,
  s32 = function(a, d) return memory.read_s32_be(a, d) end,
  f32 = function(a, d) return memory.readfloat(a, true, d) end,
  s8 = function(a, d) return memory.read_s8(a, d) end,
  u16le = function(a, d) return memory.read_u16_le(a, d) end,
  s16le = function(a, d) return memory.read_s16_le(a, d) end,
  u32le = function(a, d) return memory.read_u32_le(a, d) end,
}

-- Somente leitura, para descobrir e verificar endereços; a policy nunca recebe isto.
local function dump_hex(domain, addr, len)
  local bytes = memory.read_bytes_as_array(addr, len, domain)
  local out = {}
  for i = 1, #bytes do out[i] = string.format("%02x", bytes[i]) end
  return table.concat(out)
end

local handlers = {}

function handlers.STEP(id, args)
  local mask, x, y, rep, want = tonumber(args[1]), tonumber(args[2]), tonumber(args[3]),
                                tonumber(args[4]), tonumber(args[5])
  if not (mask and x and y and rep and want) or rep < 1 or rep > 16 or x < -128 or x > 127
      or y < -128 or y > 127 then
    send("ERR " .. id .. " STEP inválido")
    return
  end
  for _ = 1, rep do
    apply(mask, x, y)
    emu.frameadvance()
  end
  local bytes = 0
  if want == 1 then bytes = shot() end
  send(string.format("OK %d %d %d %d %d", id, emu.framecount(), lagged(), emu.lagcount(), bytes))
end

-- Demonstração: captura o frame que o humano está vendo, deixa o frame andar sem tocar em nenhum controle
-- e devolve o input efetivo da porta pedida.
function handlers.OBSERVE(id, args)
  local port = tonumber(args[1]) or 1
  local bytes = shot()
  emu.frameadvance()
  local mask, x, y = read_input(port)
  send(string.format("IN %d %d %d %d %d %d %d", id, emu.framecount(), lagged(), bytes, mask, x, y))
end

function handlers.LOAD(id, args)
  release()
  if savestate.load(args[1], true) then
    send(string.format("OK %d %d %d %d %d", id, emu.framecount(), 0, emu.lagcount(), shot()))
  else
    send("ERR " .. id .. " savestate não carregou")
  end
end

function handlers.SAVE(id, args)
  savestate.save(args[1], true)
  send(string.format("OK %d %d %d %d %d", id, emu.framecount(), 0, emu.lagcount(), 0))
end

function handlers.READ(id, args)
  local domain, addr, kind = args[1], tonumber(args[2]), args[3]
  local reader = READERS[kind]
  if not (reader and addr) then
    send("ERR " .. id .. " READ inválido")
    return
  end
  send("VAL " .. id .. " " .. tostring(reader(addr, domain)))
end

function handlers.DUMP(id, args)
  local domain, addr, len = args[1], tonumber(args[2]), tonumber(args[3])
  if not (domain and addr and len) or len < 1 or len > 0x10000 then
    send("ERR " .. id .. " DUMP inválido")
    return
  end
  send("VAL " .. id .. " " .. dump_hex(domain, addr, len))
end

-- Só existe com setup_ports ligado na abertura: o modo de jogo nunca consegue passar a controlar o P1.
function handlers.PORTS(id, args)
  if setup_ports == nil then
    send("ERR " .. id .. " PORTS só no preparo")
    return
  end
  ports = {}
  for p in string.gmatch(tostring(args[1] or ""), "%d+") do ports[#ports + 1] = tonumber(p) end
  send("VAL " .. id .. " ok")
end

function handlers.SPEED(id, args)
  client.speedmode(tonumber(args[1]) or 100)
  send("VAL " .. id .. " ok")
end

function handlers.PING(id)
  send("VAL " .. id .. " " .. emu.framecount())
end

function handlers.QUIT(id)
  release()
  send("VAL " .. id .. " bye")
  running = false
end

event.onexit(release)
-- Treino roda várias vezes mais rápido que o normal e em paralelo: o som só atrapalha.
client.SetSoundOn(false)

local function token(v)
  if v == nil or v == "" then return "none" end
  return (string.gsub(tostring(v), "%s", "_"))
end

send(string.format("HELLO %d %d %s %s %d", PROTO, player, token(emu.getsystemid()),
  token(gameinfo.getromhash()), emu.framecount()))
-- O socket só existe depois do primeiro envio; o timeout tem que vir depois dele.
comm.socketServerSetTimeout(timeout_ms)

local misses = 0
while running do
  local msg = comm.socketServerResponse()
  if msg == nil or msg == "" then
    misses = misses + 1
    release()
    emu.frameadvance()
  else
    misses = 0
    local parts = {}
    for p in string.gmatch(msg, "%S+") do parts[#parts + 1] = p end
    local op, id = parts[1], parts[2] or "0"
    local args = {}
    for i = 3, #parts do args[#args + 1] = parts[i] end
    local h = handlers[op]
    if h then h(id, args) else send("ERR " .. id .. " operação desconhecida " .. tostring(op)) end
  end
end
release()
emu.frameadvance()
