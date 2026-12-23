"""Funnel stage (TOFU / MOFU / BOFU) of a campaign. The ONE rule: the build scripts call it and the dashboard's
stageOf() mirrors it from the same config lists.
  1. a standalone stage token anywhere in the name
  2. a keyword in the name, first match wins
  3. the conversion point
  4. otherwise None: unmapped, shown only under "All stages" """
import re

import config

_TOK = re.compile(r"(?:^|[_\s\-(])(%s)(?=$|[_\s\-)])" % "|".join(config.STAGE_TOKENS))


def stage_of(camp, cp=None):
    name = (camp or "").strip().lower()
    m = _TOK.search(name)
    if m:
        return config.STAGE_TOKENS[m.group(1)]
    for key, stage in config.STAGE_KEYWORDS:
        if key in name:
            return stage
    return config.STAGE_BY_POINT.get(cp)
