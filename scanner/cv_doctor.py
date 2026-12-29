"""CV Doctor: Analyzes a job posting against Thong Hoang Trinh's CV and produces
actionable, concrete CV tailoring fixes, bullet reordering, ATS keywords,
gap mitigation strategies, and personalized recruiter outreach pitches.
"""
from __future__ import annotations

import re
from typing import Any

from .models import Job

# Core bullet database synced with cv/cv_qa_v4.html & cv/cv_presales.html
CV_EXPERIENCE_BULLETS = {
    "telecom_automation": {
        "domain": "telecom",
        "tags": ["robot framework", "python", "api testing", "rest api", "telecom", "sdn", "snmp"],
        "bullet": (
            "Maintained and extended Node Designer test suites for a multilayer SDN controller "
            "(IP/MPLS and optical) using a three-layer Robot Framework + Python architecture (Robot, API, "
            "and Functions layers), covering UNE provisioning, bulk transactions, and SNMP trap-to-alarm mapping."
        ),
        "source": "TMA Solutions / US Telecom Client"
    },
    "ci_triage_pipeline": {
        "domain": "ci/cd",
        "tags": ["jenkins", "ci/cd", "triage", "python", "regression", "root cause"],
        "bullet": (
            "Built an internal CI-checker pipeline in Python that pulls Jenkins/Tango results, labels root-cause "
            "versus cascade failures, tracks new versus recurring issues, and classifies regressions against baselines, "
            "replacing manual build-log digging."
        ),
        "source": "TMA Solutions / US Telecom Client"
    },
    "flaky_triage_analysis": {
        "domain": "ci/cd",
        "tags": ["jenkins", "triage", "root cause", "regression", "flaky"],
        "bullet": (
            "Owned daily nightly-run triage across develop, master, and release branches (Jenkins + Tango); "
            "analyzed 200+ historical CI runs to separate distinct product regressions from flaky behavior and "
            "patched broken upgrade-validation, import/export, and framework data flows."
        ),
        "source": "TMA Solutions / US Telecom Client"
    },
    "snmp_fault_management": {
        "domain": "telecom",
        "tags": ["snmp", "alarm", "telecom", "api testing", "integration testing"],
        "bullet": (
            "Built and verified SNMP trap-to-alarm and trap-to-event mapping across all 4 operations "
            "(Fixed, Copy, Substitution, Reference), including timestamp validation and regex port matching "
            "checked end-to-end in Fault Manager and Event Manager."
        ),
        "source": "TMA Solutions / US Telecom Client"
    },
    "security_appliance_qe": {
        "domain": "security",
        "tags": ["security", "linux", "wsl", "ssh", "vsphere", "kvm", "appliance"],
        "bullet": (
            "Owned release quality gate (build, install, upgrade, function, performance, security patches, "
            "and hypervisor coverage on vSphere and KVM) for an enterprise on-prem browser-isolation appliance, "
            "testing across multi-worker architectures and Admin Portal policies."
        ),
        "source": "TMA Solutions / US Cybersecurity Client"
    },
    "selenium_pom_automation": {
        "domain": "web_ui",
        "tags": ["selenium", "page object", "python", "gitlab", "jenkins", "ui automation"],
        "bullet": (
            "Maintained and debugged existing Python Selenium UI automation suites (Page Object Model, data-driven) "
            "integrated with GitLab CI and Jenkins CI across enterprise Admin Portal security workflows."
        ),
        "source": "TMA Solutions / US Cybersecurity Client"
    },
    "linux_virtualization_ops": {
        "domain": "devops",
        "tags": ["linux", "ssh", "wsl", "ovftool", "vmware", "vsphere", "kvm"],
        "bullet": (
            "Executed automated appliance deploy, destroy, and upgrade flows (import OVA to vSphere via ovftool, "
            "convert to qcow2 for KVM) working daily in Linux, WSL, and SSH environments."
        ),
        "source": "TMA Solutions / US Cybersecurity Client"
    },
    "high_volume_execution": {
        "domain": "manual_qc",
        "tags": ["regression", "functional testing", "test case design", "boundary value", "exploratory", "defect tracking"],
        "bullet": (
            "Authored 220+ structured test specifications covering functional, integration, boundary, and edge scenarios; "
            "executed release cycles across 7 major versions (v7.0.0–v13.0.0) with zero escaped critical defects within "
            "owned scope, logging 137 pre-release defects with clear reproduction steps."
        ),
        "source": "Nexon Networks Vina"
    },
    "fastethernet_regression_rca": {
        "domain": "telecom",
        "tags": ["root cause", "rca", "regression", "api testing", "microservices", "triage", "jenkins", "python"],
        "bullet": (
            "Traced a daily nightly regression on develop/master branches to a FastEthernet (100M) port upload regression "
            "in a backend microservice; proved with A/B reproductions across 3 clusters, direct API calls, and service logs, "
            "mapping it to the introducing build."
        ),
        "source": "TMA Solutions / US Telecom Client"
    },
    "autoflow_automation": {
        "domain": "automation",
        "tags": ["automation", "ocr", "power automate", "process improvement"],
        "bullet": (
            "Built AutoFlow, an internal test automation tool using Power Automate Desktop and OCR validation, "
            "reducing manual verification effort by 35–40%."
        ),
        "source": "Nexon Networks Vina"
    },
    "pic_international_collab": {
        "domain": "collaboration",
        "tags": ["agile", "jira", "scrum", "communication", "korean", "english", "lead"],
        "bullet": (
            "Served as Person In Charge (PIC) for the KWC and RW projects in parallel from Dec 2025, owning requirements clarification, "
            "defect triage, and release validation with Korean QA, Dev, and PM teams."
        ),
        "source": "Nexon Networks Vina"
    },
    "cross_platform_gaming": {
        "domain": "gaming",
        "tags": ["gaming", "game", "mobile testing", "android", "ios", "cross-platform", "regression"],
        "bullet": (
            "Executed cross-platform manual testing on MapleStory Worlds across Windows, macOS, Android, and iOS, "
            "ensuring consistent functionality, performance, and user experience."
        ),
        "source": "Nexon Networks Vina"
    },
    "claude_code_ai": {
        "domain": "ai",
        "tags": ["ai", "chatgpt", "claude", "notion ai", "test case design", "productivity"],
        "bullet": (
            "Certified in Claude Code in Action (Anthropic Education, 2026); leveraged AI tools (ChatGPT, Claude) "
            "for test/script drafting, log fingerprinting, and HLD documentation, with all outputs strictly verified "
            "against real logs and A/B lab runs."
        ),
        "source": "Anthropic / Nexon / TMA"
    },
    "hld_feature_design": {
        "domain": "telecom",
        "tags": ["hld", "test case design", "snmp", "agile", "scrum", "documentation", "pre-sales", "implementation"],
        "bullet": (
            "Authored High-Level Design (HLD) test approaches, use-case documentation, and 35-item requirement checklists "
            "for new network inventory features, aligning developers, V&V, and stakeholders prior to implementation."
        ),
        "source": "TMA Solutions / US Telecom Client"
    },
    "security_policy_validation": {
        "domain": "security",
        "tags": ["security", "saml sso", "pac proxy", "dlp", "appliance", "networking", "tcp/ip"],
        "bullet": (
            "Validated enterprise Admin Portal security policies end-to-end: web/email DLP policies, SAML SSO authentication, "
            "four PAC proxy routing modes, TLS certificates, and audit compliance logs."
        ),
        "source": "TMA Solutions / US Cybersecurity Client"
    }
}

# Concrete mitigation strategies for common skills flagged as "gaps"
GAP_MITIGATION_GUIDES = {
    "playwright": (
        "Transferable Architecture: Highlight your hands-on maintenance and debugging of Python Page Object Model (POM) "
        "Selenium and multi-layer Robot Framework suites. Explain how strict separation of locators and test flows "
        "lets you ramp up on Playwright syntax quickly using your existing debugging workflow."
    ),
    "cypress": (
        "Transferable Concept: Point to your experience maintaining Python + Selenium POM UI suites, "
        "REST API verification (Swagger), and CI execution pipelines on GitLab and Jenkins."
    ),
    "java": (
        "Language Transferability: Emphasize your experience working within multi-layer automation frameworks "
        "(Robot Framework / Python API & Functions layers) and debugging, adapting, and verifying automated test flows in CI."
    ),
    "docker": (
        "Linux/Container Familiarity: Highlight your daily command-line work in Linux, WSL, and VM hypervisors (vSphere, KVM, ovftool). "
        "Mention you manage local Dockerized testing environments and understand service isolation."
    ),
    "kubernetes": (
        "Infrastructure Context: Reference your telecom microservice triage experience on a multilayer SDN platform—correlating "
        "deployed microservice versions from build consoles and inspecting pod-level logs."
    ),
    "appium": (
        "Cross-Platform Mobile Base: Highlight hands-on mobile testing on MapleStory Worlds across Android and iOS, "
        "and combine that with your Python Selenium automation foundations."
    ),
    "jmeter": (
        "Load & Performance Transfer: Emphasize your performance/stress triage experience on enterprise security appliances "
        "and analyzing bulk-provisioning limits on a multilayer SDN platform."
    ),
    "k6": (
        "Modern Load Testing: Reference your REST API automation and bulk transaction validation experience."
    ),
    "aws": (
        "Cloud Context: Highlight experience with virtualized multi-tier cloud/on-prem appliances, SAML SSO, proxy PAC modes, and network topology."
    ),
    "istqb": (
        "Formal Testing Foundations: Highlight 2+ years of formal STLC/SDLC test engineering (220+ test specs, "
        "Boundary Value Analysis, Equivalence Partitioning, Risk-Based Testing) across 7 major release cycles."
    )
}


class CVDoctor:
    """Generates tailored CV guidance and fixes for any job."""

    def __init__(self, profile: dict):
        self.profile = profile
        self.candidate = profile.get("candidate", {})
        self.candidate_name = self.candidate.get("name", "Thong Hoang Trinh")
        self.years_exp = self.candidate.get("years_experience", 2)

    def analyze(self, job: Job) -> dict[str, Any]:
        """Produces a complete CV action plan for the target job."""
        matched_set = {s.lower() for s in job.matched_skills}
        gaps_set = {g.lower() for g in job.gaps}
        domains_set = {d.lower() for d in job.domains}
        job_text = f"{job.title} {job.description}".lower()

        # 1. Select and rank the top CV bullets to lead with
        scored_bullets = []
        for bullet_id, data in CV_EXPERIENCE_BULLETS.items():
            pts = 0
            # Domain alignment
            if data["domain"] in domains_set:
                pts += 5
            # Matching tags
            for t in data["tags"]:
                if t in matched_set or t in job_text:
                    pts += 3
            # Specific keyword matches in job title
            for t in data["tags"]:
                if t in job.title.lower():
                    pts += 4
            scored_bullets.append((pts, bullet_id, data))

        scored_bullets.sort(key=lambda x: x[0], reverse=True)
        top_bullets = [b[2] for b in scored_bullets[:4]]

        # 2. Generate customized Elevator Pitch (Summary for CV top)
        summary_pitch = self._generate_summary(job, domains_set, matched_set)

        # 3. Gap mitigation talking points
        gap_mitigations = []
        for gap in job.gaps:
            gap_clean = gap.lower().strip()
            for key, advice in GAP_MITIGATION_GUIDES.items():
                if key in gap_clean or gap_clean in key:
                    gap_mitigations.append({
                        "skill": gap,
                        "advice": advice
                    })
                    break
            if len(gap_mitigations) >= 3:
                break

        # 4. ATS Keywords recommendation
        high_impact_ats = [s for s in job.matched_skills if s in [
            "python", "robot framework", "jenkins", "selenium", "rest api", "api testing",
            "ci/cd", "regression", "root cause", "sql", "linux", "agile", "jira", "swagger"
        ]]
        missing_to_add = []
        common_ats = ["pytest", "git", "bash", "linux", "sdlc", "rest api", "bdd", "smoke testing"]
        for cat in common_ats:
            if cat in job_text and cat not in matched_set:
                missing_to_add.append(cat)

        # 5. Pre-Apply Checklist
        checklist = self._build_checklist(job)

        # 6. Recruiter Outreach Note (LinkedIn / Cover Letter)
        outreach_note = self._generate_outreach(job, summary_pitch, top_bullets)

        return {
            "job_id": job.id,
            "title": job.title,
            "company": job.company,
            "match_pct": job.match_pct,
            "summary_pitch": summary_pitch,
            "top_bullets": top_bullets,
            "gap_mitigations": gap_mitigations,
            "high_impact_ats": high_impact_ats[:8],
            "missing_to_add": missing_to_add[:5],
            "checklist": checklist,
            "outreach_note": outreach_note,
        }

    def _generate_summary(self, job: Job, domains: set[str], matched: set[str]) -> str:
        # Determine focus flavor
        title = job.title.strip()
        comp = job.company.strip()

        if "sdet" in title.lower() or "automation" in title.lower():
            role_type = "Quality Engineer & Test Automation Specialist"
        else:
            role_type = "Detail-oriented Quality Engineer (QA / Automation)"

        highlights = []
        if "telecom" in domains or "network" in domains:
            highlights.append("telecom SDN network automation")
        if "security" in domains:
            highlights.append("virtual security appliance quality gates")
        if "gaming" in domains:
            highlights.append("high-volume multi-platform game releases (Nexon)")
        if not highlights:
            highlights.append("three-layer Python/Robot Framework test automation")

        tech_stack = []
        if "python" in matched or "python" in job.title.lower():
            tech_stack.append("Python")
        if "robot framework" in matched:
            tech_stack.append("Robot Framework")
        if "selenium" in matched:
            tech_stack.append("Selenium POM")
        if "jenkins" in matched or "ci/cd" in matched:
            tech_stack.append("Jenkins CI nightly triage")
        if "api testing" in matched or "rest api" in matched:
            tech_stack.append("REST API test engineering")

        stack_str = ", ".join(tech_stack) if tech_stack else "Python, Robot Framework, Jenkins, and API testing"

        return (
            f"{role_type} with 2+ years of hands-on experience specializing in {highlights[0]}, "
            f"leveraging {stack_str}. Strong track record in deep root-cause analysis (A/B cluster reproduction, "
            f"microservice log correlation), automated CI triage pipelines, and cross-border delivery across 7 release cycles. "
            f"Seeking to bring immediate reliability and troubleshooting speed as {title} at {comp}."
        )

    def _build_checklist(self, job: Job) -> dict[str, Any]:
        items = []

        # Years
        has_senior_flag = any("yrs required" in f for f in job.flags)
        if has_senior_flag:
            flag_str = next(f for f in job.flags if "yrs required" in f)
            items.append({
                "category": "Years Experience",
                "status": "warning",
                "text": f"Job mentions {flag_str}. Candidate has 2+ solid years. Frame your experience as Junior-Mid with fast execution."
            })
        else:
            items.append({
                "category": "Years Experience",
                "status": "pass",
                "text": "Experience alignment: 2+ professional years in QA & test automation matches target criteria."
            })

        # Location / Work mode
        if job.bucket == "vn":
            items.append({
                "category": "Location",
                "status": "pass",
                "text": f"Located in {job.location or 'Ho Chi Minh City'} — full local eligibility."
            })
        elif job.bucket == "remote":
            items.append({
                "category": "Work Mode",
                "status": "pass",
                "text": "Global/APAC Remote role. English fluency (ex-English teacher) and asynchronous international experience (US/Korea teams) qualify you."
            })

        # Languages
        has_foreign_flag = any("japanese" in f.lower() or "french" in f.lower() for f in job.flags)
        if has_foreign_flag:
            items.append({
                "category": "Language Check",
                "status": "danger",
                "text": "Requires foreign language specified in flags (e.g. Japanese). Verify before submitting."
            })
        else:
            items.append({
                "category": "Language Check",
                "status": "pass",
                "text": "English (Fluent verbal/written) meets international standard."
            })

        return items

    def _generate_outreach(self, job: Job, summary: str, top_bullets: list[dict]) -> str:
        b1 = top_bullets[0]["bullet"] if top_bullets else ""
        return (
            f"Hi Hiring Team at {job.company},\n\n"
            f"I came across the {job.title} role and wanted to reach out directly. "
            f"Over the past 2+ years, I have specialized in test automation and CI/CD triage—most recently "
            f"maintaining multi-layer Robot Framework and Python test suites at TMA Solutions for a US telecom client.\n\n"
            f"In my recent work, I {b1.lower()[:140]}...\n\n"
            f"I bring hands-on experience isolating complex product defects via A/B cluster reproduction and log correlation, "
            f"automating CI triage workflows in Python, and collaborating daily in fluent English with US and Korean teams.\n\n"
            f"I would welcome the opportunity to discuss how my automation experience aligns with {job.company}'s testing goals. "
            f"My CV and portfolio are available for your review.\n\n"
            f"Best regards,\n"
            f"Thong Hoang Trinh\n"
            f"https://www.linkedin.com/in/thong-trinh-0a5551198"
        )
