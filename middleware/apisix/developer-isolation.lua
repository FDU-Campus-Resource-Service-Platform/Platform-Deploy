-- Select the matching developer's Nacos instances, or the shared DEV baseline.
return function(conf, ctx)
    local core = require("apisix.core")
    local nacos = require("apisix.discovery.nacos")
    local developer = core.request.header(ctx, "X-Developer")
    if developer and not ngx.re.match(developer, [[^[A-Za-z0-9._-]{1,64}$]], "jo") then
        developer = nil
    end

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
    local developer_instances = {}
    for _, instance in ipairs(instances) do
        local instance_developer = instance.metadata and instance.metadata.developer
        if not instance_developer or instance_developer == "" then
            core.table.insert(baseline, instance)
        elseif developer and instance_developer == developer then
            core.table.insert(developer_instances, instance)
        end
    end

    local selected = baseline
    local gray_hit = false
    local gray_target = "baseline"
    if developer and #developer_instances > 0 then
        selected = developer_instances
        gray_hit = true
        gray_target = developer
    elseif developer then
        core.log.warn("[DeveloperIsolation] No instance for ", developer, "; using DEV baseline")
    end

    core.response.set_header("X-Development-Gray-Hit", tostring(gray_hit))
    core.response.set_header("X-Development-Gray-Target", gray_target)

    if #selected == 0 then
        return core.response.exit(503, {
            message = "No matching developer or DEV baseline instance",
            service = service_name,
        })
    end

    local selected_upstream = core.table.clone(upstream)
    selected_upstream.discovery_type = nil
    selected_upstream.service_name = nil
    selected_upstream.nodes = {}
    for _, instance in ipairs(selected) do
        core.table.insert(selected_upstream.nodes, {
            host = instance.host or instance.ip,
            port = instance.port,
            weight = instance.weight or 1,
        })
    end
    ctx.upstream_conf = selected_upstream
end
