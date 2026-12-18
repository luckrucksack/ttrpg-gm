# The old PDF pipeline. Retired.
#
# `pipeline/` held two parallel pipelines — one Foundry-flavoured, one
# CozyVTT-flavoured — with separate readers, prompts, model ids and truncation
# bugs. Both are `adventurekit/` now. The modules here are shims so an old
# command fails with the new one instead of a traceback; nothing imports them.
