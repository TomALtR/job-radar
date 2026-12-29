"""Source registry. Each collector: fn(source_cfg, http) -> list[Job]."""
from .company_ats import company_ats_source
from .facebook import facebook_source
from .freelance import freelancer
from .goodjobs import goodjobs
from .itviec_direct import scrape_itviec_direct
from .jobspy_src import jobspy_source
from .remote import arbeitnow, himalayas, jobicy, remoteok, remotive, weworkremotely, workingnomads
from .vn_direct import topdev_direct, vietnamworks_direct

REGISTRY = {
    "goodjobs": goodjobs,
    "itviec_direct": scrape_itviec_direct,
    "topdev_direct": topdev_direct,
    "vietnamworks_direct": vietnamworks_direct,
    "company_ats": company_ats_source,
    "jobspy": jobspy_source,
    "facebook": facebook_source,
    "remoteok": remoteok,
    "remotive": remotive,
    "jobicy": jobicy,
    "himalayas": himalayas,
    "weworkremotely": weworkremotely,
    "workingnomads": workingnomads,
    "arbeitnow": arbeitnow,
    "freelancer": freelancer,
}
