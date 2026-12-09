# Product Requirements Document (PRD)

- **Document Owner:** Jack Lausch
- **Last Updated:** 12/9/2026
- **Status:** Draft
- **Priority Scale:** (P1) Lowest — (P5) Highest / Mandatory

> **Note:** This document is notional, and not all requirements or capabilities described herein are integrated into the product.

---

## 1. Overview & Objectives

- **Product Summary:** Football play analytics tool for defensive analytical staff to anticipate likely opponent plays. This tool addresses the time-consuming analysis required to understand what a specific opponent will do against a user's specific defense and how effective that course of action may be.
- **Target User / Persona:** Defensive Analysis Staff Member
- **Success Metrics:**
  - Achieve a 60% WAU rate over the course of the first six games of the season.
  - Achieve renewals for next season from 40% of teams on contract.
  - Achieve a 40% rate of WAUs completing tasks two or more days per game week.

---

## 2. Functional Requirements

- **2.1** The product shall enable users to see the most likely opponent plays in specific circumstances. (P5)
- **2.2** The product shall show users the most likely outcome for both teams in the given courses of action. (P5)
- **2.3** The product shall display data on a single dashboard. (P4)
- **2.4** The product shall allow users to see overall general statistics related to both teams. (P3)
- **2.5** The product shall focus on team vs. team statistics, then fall back on league statistics when the sample size is insufficient. (P2)

---

## 3. System Performance & SLAs

- **3.1** The product shall maintain 99.9% monthly uptime availability excluding scheduled maintenance windows. (P5)
- **3.2** The product shall generate play responses within 1.5 seconds. (P4)
- **3.3** The product shall render the interactive dashboard within 1.5 seconds. (P3)

---

## 4. UX/UI, Workflows & Accessibility

- **4.1 Responsive Layout & Field Interaction:** The product shall maintain full usability across viewports from 1280px down to 375px without horizontal scrolling or overlapping elements, reflowing input panels into a single column at narrow widths while scaling the interactive field, yard lines, and position markers proportionally. (P4)
- **4.2 Field Input Accessibility:** The product shall allow users to designate ball location via graphical interaction or accessible numeric/selection controls, providing explicit text descriptions for position and line to gain. (P4)
- **4.3 Standards Compliance:** The product shall conform to WCAG 2.1 Level AA criteria, featuring programmatic labeling, visible focus indicators, logical keyboard navigation, and keyboard-equivalent inputs for all pointer operations. (P4)
- **4.4 Assistive Telemetry & Contrast:** The product shall communicate loading states, verification warnings, empty results, and system errors to assistive technologies via standard ARIA attributes, ensuring compliant color contrast and avoiding reliance on visual cues alone. (P4)
- **4.5 Team Identification:** The product shall explicitly state team designations and possession status in text to eliminate reliance on colors or visual assets. (P4)
- **4.6 End-to-End Workflow:** The product shall support a sequential user flow encompassing team selection, game state entry, field position designation, optional environmental inputs, and analytical report generation. (P3)
- **4.7 Terminal Terminology & Units:** The product shall default to an English light interface utilizing standard U.S. football terms and customary units, explicitly displaying null indicators for unrecorded values. (P2)
- **4.8 Analytical Attribution & Limitations:** The product shall frame outputs as historical decision support metrics, presenting sample sizes, confidence ranges, data sources, and systemic constraints alongside computed figures. (P2)

---

## 5. Data Model, APIs & Ecosystem Integrations

- **5.1** The product shall utilize `nflverse` data only up to the time of kickoff. (P5)
- **5.2** The product shall run locally on the user's machine. (P5)
- **5.3** The product shall provide extra weight to current season statistics and behaviors, with lesser weight applied to each coach's and team's behaviors in previous seasons. (P3)

---

## 6. Maintainability, Observability & Data Lifecycle

- **6.1 Modular Architecture:** The product shall isolate data ingestion, feature generation, statistical engines, replay logic, staff verification, API endpoints, and UI presentation within distinct modules featuring explicit interfaces. (P5)
- **6.2 Data Storage & Recovery:** The product shall maintain immutable `nflverse` pulls as the primary cached source, segregating raw datasets and manifests (containing pull timestamps, row counts, and SHA-256 hashes) from ingested features and outputs. (P5)

---

## 7. Security, Privacy & Reliability Testing

- **7.1 Local Security & Exposure Controls:** The product shall restrict the FastAPI service to localhost bindings, exclude raw and cached files from export packages, validate all input endpoints, operate on supported Python environments, and mitigate cross-site scripting alongside unauthorized network exposure. (P5)
- **7.2 System Reliability & Fallbacks:** The product shall retain the most recent verified cache or build during ingestion or analytical pipeline failures, validating staff verification limits, missing records, replay functions, and routing errors through structured logging and diagnostic messaging. (P4)
- **7.3 Verification & Architectural Scope:** The product shall undergo automated unit, integration, and dependency vulnerability testing alongside end-to-end browser validation across the two latest desktop releases, explicitly detailing non-supported cloud hosting, multi-tenancy, RBAC, TLS encryption, or remote backup capabilities. (P4)

---

## 8. Open Questions

- Can we implement player field positioning data to increase the statistical accuracy?
- Can we integrate formation-based statistics to enhance the accuracy of the determined plays?
- Can we acquire paid service options such as Pro Football Focus to enhance the statistical validity of the calls?

---

## 9. Milestones

- **PRD & Architecture Sign-off:** 12/7/2026
- **Interactive Prototype / UX Freeze:** 12/8/2026
- **Internal Alpha (Feature Complete):** N/A
- **Code Freeze & Security Audit Complete:** N/A
- **Closed Beta Launch:** N/A
- **General Availability (GA):** 12/9/2026
