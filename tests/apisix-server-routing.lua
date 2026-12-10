-- 用真实 Lua 执行网关筛选脚本，验证开发者请求也不会进入个人电脑。
local source = assert(io.open(arg[1], "r")):read("*a")
local route = assert(loadstring(source))()
local nodes = {}
local response_headers = {}
local core = {
    request = {header = function() return "alice" end},
    log = {warn = function() end},
    table = {
        insert = table.insert,
        clone = function(value)
            local copy = {}
            for key, item in pairs(value) do copy[key] = item end
            return copy
        end,
    },
    response = {
        set_header = function(key, value) response_headers[key] = value end,
        exit = function(status) return status end,
    },
}
package.loaded["apisix.core"] = core
package.loaded["apisix.discovery.nacos"] = {nodes = function() return nodes end}

local function context()
    return {matched_route = {value = {upstream = {
        discovery_type = "nacos", service_name = "platform-identity-service", type = "roundrobin",
    }}}}
end

nodes = {
    {host = "127.0.0.1", port = 18084, metadata = {developer = "alice"}},
    {host = "127.0.0.1", port = 18084, metadata = {developer = "bob"}},
    {host = "172.30.0.11", port = 18084, metadata = {}},
}
local ctx = context()
route({}, ctx)
assert(#ctx.upstream_conf.nodes == 1)
assert(ctx.upstream_conf.nodes[1].host == "172.30.0.11")
assert(response_headers["X-Development-Gray-Target"] == "baseline")

nodes = {{host = "127.0.0.1", port = 18084, metadata = {developer = "alice"}}}
assert(route({}, context()) == 503)
print("APISIX server-only routing: 2 cases passed")
