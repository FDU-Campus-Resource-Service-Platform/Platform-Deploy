-- 网关只访问服务器公共实例；个人实例仅供开发者本机微服务直连。
return function(conf, ctx)
    local core = require("apisix.core")
    local nacos = require("apisix.discovery.nacos")

    local route = ctx.matched_route
    local upstream = route and route.value and route.value.upstream
    if not upstream or upstream.discovery_type ~= "nacos" or not upstream.service_name then
        return
    end

    local service_name = upstream.service_name
    local instances = nacos.nodes(service_name)
    if not instances then
        core.log.warn("[DeveloperIsolation] Nacos has no instance list for ", service_name)
        return core.response.exit(503, {
            message = "Nacos instance list is not available",
            service = service_name,
        })
    end

    local baseline = {}
    for _, instance in ipairs(instances) do
        local instance_developer = instance.metadata and instance.metadata.developer
        if not instance_developer or instance_developer == "" then
            core.table.insert(baseline, instance)
        end
    end

    core.response.set_header("X-Development-Gray-Hit", "false")
    core.response.set_header("X-Development-Gray-Target", "baseline")

    if #baseline == 0 then
        return core.response.exit(503, {
            message = "No server instance is available",
            service = service_name,
        })
    end

    local selected_upstream = core.table.clone(upstream)
    selected_upstream.discovery_type = nil
    selected_upstream.service_name = nil
    selected_upstream.nodes = {}
    for _, instance in ipairs(baseline) do
        core.table.insert(selected_upstream.nodes, {
            host = instance.host or instance.ip,
            port = instance.port,
            weight = instance.weight or 1,
        })
    end
    ctx.upstream_conf = selected_upstream
end
