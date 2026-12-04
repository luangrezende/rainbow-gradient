-- Ponte EmuHawk <-> snes_gym (protocolo em src/snes_gym/bridge/protocol.py).
-- Só controla a porta do jogador da IA; as outras ficam com quem as estiver usando.
-- Se o Python não responder dentro do timeout, o frame anda com o controle da IA neutro: nunca repete a última ação.

local PROTO = 2
-- Mesma ordem de SNES_BUTTONS em game.py: o bit i da máscara é o botão i.
local BUTTONS = { "Up", "Down", "Left", "Right", "B", "A", "Y", "X", "L", "R", "Select", "Start" }

local function cfg(key, default)
  local v = userdata.get(key)
  if v == nil then return default end
  return v
end

local player = tonumber(cfg("player", 1))
local timeout_ms = tonumber(cfg("timeout_ms", 5000))
local running = true

-- Com o argumento controller, joypad.set percorre só os botões daquela porta; sem ele, mexeria nas outras.
local function apply(mask)
  local t = {}
  for i, name in ipairs(BUTTONS) do
    t[name] = (math.floor(mask / 2 ^ (i - 1)) % 2) == 1
  end
  joypad.set(t, player)
end

local function release()
  apply(0)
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
  s8 = function(a, d) return memory.read_s8(a, d) end,
  u16le = function(a, d) return memory.read_u16_le(a, d) end,
  s16le = function(a, d) return memory.read_s16_le(a, d) end,
  u32le = function(a, d) return memory.read_u32_le(a, d) end,
  u16 = function(a, d) return memory.read_u16_be(a, d) end,
  s16 = function(a, d) return memory.read_s16_be(a, d) end,
  u32 = function(a, d) return memory.read_u32_be(a, d) end,
  s32 = function(a, d) return memory.read_s32_be(a, d) end,
}

local handlers = {}

function handlers.STEP(id, args)
  local mask, rep, want = tonumber(args[1]), tonumber(args[2]), tonumber(args[3])
  if not (mask and rep and want) or rep < 1 or rep > 16 then
    send("ERR " .. id .. " STEP inválido")
    return
  end
  for _ = 1, rep do
    apply(mask)
    emu.frameadvance()
  end
  local bytes = 0
  if want == 1 then bytes = comm.mmfScreenshot() end
  send(string.format("OK %d %d %d %d", id, emu.framecount(), lagged(), bytes))
end

function handlers.LOAD(id, args)
  release()
  if savestate.load(args[1], true) then
    send(string.format("OK %d %d %d %d", id, emu.framecount(), 0, comm.mmfScreenshot()))
  else
    send("ERR " .. id .. " savestate não carregou")
  end
end

function handlers.SAVE(id, args)
  savestate.save(args[1], true)
  send("VAL " .. id .. " ok")
end

-- Somente leitura: domínio:endereço:tipo por campo, um valor por campo na resposta.
function handlers.READ(id, args)
  local out = {}
  for i, spec in ipairs(args) do
    local domain, addr, kind = string.match(spec, "^([^:]+):(%d+):(%w+)$")
    local reader = READERS[kind or ""]
    if not (reader and addr) then
      send("ERR " .. id .. " READ inválido: " .. spec)
      return
    end
    out[i] = tostring(reader(tonumber(addr), domain))
  end
  send("VAL " .. id .. " " .. table.concat(out, " "))
end

-- Somente leitura, em hex: é o que a busca de endereços usa; nunca entra na decisão da IA.
function handlers.DUMP(id, args)
  local domain, addr, len = args[1], tonumber(args[2]), tonumber(args[3])
  if not (domain and addr and len) or len < 1 or len > 0x10000 then
    send("ERR " .. id .. " DUMP inválido")
    return
  end
  local bytes = memory.read_bytes_as_array(addr, len, domain)
  local out = {}
  for i = 1, #bytes do out[i] = string.format("%02x", bytes[i]) end
  send("VAL " .. id .. " " .. table.concat(out))
end

function handlers.SPEED(id, args)
  client.speedmode(tonumber(args[1]) or 100)
  send("VAL " .. id .. " ok")
end

function handlers.QUIT(id)
  release()
  send("VAL " .. id .. " bye")
  running = false
end

event.onexit(release)
-- O BizHawk entrega valor numérico do --userdata como número: 1 == "1" é falso em Lua.
client.SetSoundOn(tostring(cfg("sound", "0")) == "1")

local function token(v)
  if v == nil or v == "" then return "none" end
  return (string.gsub(tostring(v), "%s", "_"))
end

send(string.format("HELLO %d %d %s %s %d", PROTO, player, token(emu.getsystemid()),
  token(gameinfo.getromhash()), emu.framecount()))
-- O socket só existe depois do primeiro envio; o timeout tem que vir depois dele.
comm.socketServerSetTimeout(timeout_ms)

while running do
  local msg = comm.socketServerResponse()
  if msg == nil or msg == "" then
    release()
    emu.frameadvance()
  else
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
