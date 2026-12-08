<div align="center">

# 🚀 Product Portfolio

### Three products, each taken from problem to working software, with the PRD to show the thinking.

![Products](https://img.shields.io/badge/products-3-black?style=for-the-badge)
![Docs](https://img.shields.io/badge/each%20with-PRD%20%2B%20README-blue?style=for-the-badge)
![Privacy](https://img.shields.io/badge/design%20principle-local--first-brightgreen?style=for-the-badge)

**Product manager who defines the problem, makes the tradeoffs, and ships the build.**

</div>

---

## 🎬 Video Translator

> **Subtitle any English video into 11 language options, entirely on your own Mac.**

| | |
|---|---|
| **Problem** | Translating video usually means uploading it to a cloud service: a privacy risk, a recurring cost, and an API-key setup most people won't tolerate. |
| **User** | Anyone who needs a video subtitled without sending it anywhere. |
| **Solution** | An offline macOS app. Drop in a video, pick a language, get it back subtitled. |
| **Key product decisions** | Fully local processing (no uploads, API keys or subscriptions). One-step install that downloads everything the app needs. Language coverage chosen for underserved targets (Ukrainian, Latvian, Estonian, Lithuanian, Tagalog) alongside the major ones. |

🌍 **Ukrainian · Latvian · Estonian · Lithuanian · Japanese · German · Spanish (Latin America / Spain) · French · Italian · Tagalog**

**[📋 Product Requirements Doc](https://github.com/jacklausch-wq/Product-Portfolio/blob/main/Video%20Translator/Video%20Translator%20PRD)** · **[⚡ Install & README](https://github.com/jacklausch-wq/Product-Portfolio/blob/main/Video%20Translator/README.md)**

---

## 🚁 Phone Drone Detector

> **Turn a phone into a passive drone sensor, with a desktop console that makes sense of what it hears.**

| | |
|---|---|
| **Problem** | Drones broadcast Remote ID signals, but there's no simple way for an ordinary person to see who's flying overhead and track it over time. |
| **User** | Anyone who wants situational awareness of drones in their area. |
| **Solution** | An Android app passively picks up nearby drones (position, altitude, heading, pilot location) and uploads them to a macOS console with a live map, a searchable drone finder and sighting history. |
| **Key product decisions** | Passive listening only: no special hardware. Drone IDs are hashed on the phone before upload, so privacy is built into the architecture. Two-device design: a cheap sensor in your pocket, a powerful analysis surface on your desk. |

**[📋 Product Requirements Doc](https://github.com/jacklausch-wq/Product-Portfolio/blob/main/Jed%202/Jed%20Drone%20Detector%20PRD)** · **[⚡ Install & README](https://github.com/jacklausch-wq/Product-Portfolio/blob/main/Jed%202/README.md#jed-2)**

---

## 🏈 Football Analyst Support Tool

> **Decision support for play-calling: what's likely, what's possible, and where the explosive plays hide.**

| | |
|---|---|
| **Problem** | Analysts have plenty of football data but little help
