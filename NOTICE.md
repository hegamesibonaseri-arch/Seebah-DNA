# NOTICE — Independence, trademarks, and AI music services

Seebah DNA is an independent project. This file explains what the app does and does **not** do with
third-party music services, and how its name and its **Frendo** prompt feature relate to them.

## 1. No affiliation or endorsement

Seebah DNA is **not affiliated with, endorsed by, sponsored by, or connected to** Suno, Udio, Google,
OpenAI, Anthropic, PreSonus, Ollama, Microsoft, or any other vendor mentioned in this repository.

Product names are used only to describe **compatibility or file formats** (for example "Studio One
`.song` files" or "the four text fields hosted AI music generators accept"). That is nominative use: it
does not imply a partnership, and it does not transfer any trademark rights. All trademarks belong to
their respective owners.

**Frendo** is simply our internal name for the prompt-pack feature. It is not a product of, or a
gateway into, any AI music service.

## 2. What Frendo is — and is not

Frendo produces **plain text**: a Style field, an Exclude field, a Title, and a section-tag structure
skeleton. That is all.

It does **not**:

- call, automate, scrape, or reverse-engineer any AI music service;
- use any unofficial "Suno API" wrapper (those violate the service's terms and we do not ship one);
- log in, upload audio, download audio, or generate audio with a third party;
- send your audio, your project files, or your producer notes anywhere.

You copy the text and paste it into whatever service or tool you choose. Whatever you do there is
governed by that service's terms and your own account tier.

## 3. Prompt guardrails

Every generated prompt passes through `prompt_safety.py`:

- real artist, band, and producer names from a built-in blocklist are removed;
- imitation phrasing ("in the style of", "sounds like", "a … type beat") is removed;
- reference filenames and audio file extensions are stripped, so prompts never cite your source track;
- duplicate descriptors are collapsed and hard character limits are enforced;
- the lyrics field contains **section tags only** — no lyric lines are generated, so nothing imitates
  an existing song;
- there is no voice-cloning or "soundalike voice" feature.

**A blocklist is a guardrail, not legal clearance.** New artists, misspellings, and names in other
languages can slip through, and descriptors that are legal can still be used in ways a service forbids.
You are responsible for what you paste and for what you generate elsewhere.

## 4. Ownership of AI-generated output

Ownership, licensing, and commercial-use rights for anything an AI music service generates are set by
**that service's terms and your plan**, not by Seebah DNA. Some services assign rights only on paid
tiers, only for downloads made within a quota, or not at all for remixes. Read the terms of the service
you use before you publish or monetise anything.

Nothing in this repository grants you rights to third-party audio, artist names, or generated output.

## 5. What talks to the network

- Audio analysis and MIDI/WAV export run entirely on your machine.
- The **only** outbound requests are to the AI *text* backend you configure yourself: a local
  OpenAI-compatible server (Ollama, LM Studio, …) or, if you supply your own key, Google Gemini.
- Setting the backend to `offline` disables all network access for the app's AI features.

See section 13 of [USER_MANUAL.md](USER_MANUAL.md) for the privacy details.

## 6. License scope

The MIT license in [`LICENSE`](LICENSE) covers the source code and documentation of this repository.
It does not grant rights to third-party services, third-party trademarks, your reference recordings, or
AI output. Bundled dependencies keep their own licenses — see the License section of
[README.md](README.md).

## 7. Questions or concerns

If you believe something here oversteps a service's terms or someone's rights, open an issue at
<https://github.com/hegamesibonaseri-arch/Seebah-DNA/issues> and it will be looked at.
