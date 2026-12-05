"""Synthetic ERP landscape (regenerate with POST /api/seed). Not connected to any real ERP."""
C = [("auth","Authentication Service","service",5,"Login"),("pay","Payment Service","service",5,"Order-to-Cash"),
 ("fin","Finance Module","module",5,"Financial Close"),("proc","Procurement Module","module",4,"Procure-to-Pay"),
 ("inv","Inventory Module","module",3,"Stock Management"),("hr","HR Module","module",3,"Payroll"),
 ("crm","Customer Mgmt","module",3,"Order-to-Cash"),("rep","Reporting Service","service",2,"Reporting"),
 ("dbfin","Finance DB","database",5,""),("dbcore","ERP Core DB","database",5,""),
 ("bank","Bank API","api",4,"Order-to-Cash"),("jsync","Nightly Inventory Sync","job",2,"Stock Management"),
 ("jpay","Payroll Batch Job","job",3,"Payroll"),("gw","Integration Gateway","api",4,"Order-to-Cash"),("notify","Notification Service","service",2,"Procure-to-Pay")]
E = [("proc","dbcore","READS_FROM"),("proc","auth","AUTHENTICATES_WITH"),("proc","inv","CALLS"),("inv","dbcore","WRITES_TO"),
 ("fin","dbfin","WRITES_TO"),("fin","proc","DEPENDS_ON"),("pay","bank","CALLS"),("pay","auth","AUTHENTICATES_WITH"),
 ("crm","pay","CALLS"),("fin","pay","CALLS"),("rep","dbfin","READS_FROM"),("rep","dbcore","READS_FROM"),
 ("hr","auth","AUTHENTICATES_WITH"),("hr","dbcore","WRITES_TO"),("jsync","inv","TRIGGERS"),("jpay","hr","CALLS"),
 ("auth","dbcore","READS_FROM"),("inv","proc","DEPENDS_ON"),("crm","auth","AUTHENTICATES_WITH"),("bank","auth","AUTHENTICATES_WITH"),("gw","auth","AUTHENTICATES_WITH"),("crm","gw","CALLS"),("proc","notify","CALLS"),("notify","auth","AUTHENTICATES_WITH"),("pay","dbfin","WRITES_TO")]
BASE = {"pay":{"timeout_s":30,"retries":3,"auth_enabled":True},"proc":{"approval_limit":50000,"po_tolerance_pct":2},
 "fin":{"tls_enabled":True,"close_day":5},"auth":{"mfa_required":True,"session_min":30},
 "inv":{"reorder_pct":20},"rep":{"cache_ttl":300},"hr":{"auth_enabled":True},"crm":{"tls_enabled":True},"gw":{"rate_limit":100,"tls_enabled":True},"notify":{"retry":3},"dbcore":{"max_connections":100},"dbfin":{"max_connections":50,"backup_enabled":True},"jpay":{"cron":"0 1 * * *"}}
OVR = {("pay","prod"):{"timeout_s":60,"retries":1},("pay","staging"):{"retries":2},
 ("proc","prod"):{"approval_limit":"50000","po_tolerance_pct":5},("auth","prod"):{"mfa_required":False},
 ("fin","prod"):{"tls_enabled":False},("rep","prod"):{"cache_ttl":None},("hr","staging"):{"auth_enabled":False},
 ("gw","prod"):{"rate_limit":20,"tls_enabled":False},("notify","prod"):{"retry":0},("inv","prod"):{"reorder_pct":35,"debug_mode":True},
 ("hr","prod"):{"auth_enabled":False},("crm","prod"):{"tls_enabled":"false"},("fin","prod"):{"tls_enabled":False,"close_day":6},
 ("auth","prod"):{"mfa_required":False,"session_min":120},("rep","prod"):{"cache_ttl":None,"export_enabled":True},
 ("dbcore","prod"):{"max_connections":200},("dbfin","prod"):{"backup_enabled":False},("jpay","prod"):{"cron":"0 3 * * *"}}
VER = {("proc","prod"):"2.0",("notify","prod"):"2.0"}
def data():
    snaps = []
    for cid, *_ in C:
        for env in ("dev", "staging", "prod"):
            cfg = {**BASE.get(cid, {}), "log_level": "debug" if env == "dev" else "info", "db_host": f"{env}-db"}
            for k, v in OVR.get((cid, env), {}).items():
                if v is None: cfg.pop(k, None)
                else: cfg[k] = v
            snaps.append({"component_id": cid, "env": env, "version": VER.get((cid, env), "2.1"), "config": cfg})
    return {"components": [dict(id=a, name=b, kind=c, criticality=d, process=e) for a, b, c, d, e in C],
            "edges": [dict(src=a, dst=b, rel=r) for a, b, r in E], "snapshots": snaps}
