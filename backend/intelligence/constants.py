CRITICAL_PROCESSES = {
    "system", "system idle process", "idle",
    "explorer", "winlogon", "csrss",
    "services", "lsass", "svchost",
    "wininit", "smss", "dwm",
    "memcompression", "registry", "secure system",
    "fontdrvhost", "lsaiso", "sihost", "ctfmon",
    # Windows Security: JOC must never suggest closing the antivirus.
    "msmpeng", "mpdefendercoreservice", "nissrv",
    "securityhealthservice", "securityhealthsystray", "sgrmbroker",
}
