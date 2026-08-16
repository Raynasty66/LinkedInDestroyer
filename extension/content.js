"use strict";
// LinkedInDestroyer detection: find posts, check the kill list, condemn.
// The show lives in fx.ts; this file only decides what dies.
(() => {
    if (!LieFX)
        return; // fx declined to set up (we are in an iframe)
    const fx = LieFX;
    // Newest-markup-first selectors; LinkedIn renames its classes constantly.
    const POST_TEXT_SELECTORS = [
        "[data-testid='expandable-text-box']",
        "[data-view-name='feed-commentary']",
        "div.update-components-text",
        "span.break-words",
    ];
    const POST_CARD_SELECTORS = [
        "[data-testid='mainFeed'] [role='listitem']",
        "[data-view-name='feed-full-update']",
        "div.feed-shared-update-v2",
        "div[data-urn*='activity']",
        "article",
    ];
    // Any post mentioning one of these is destroyed on sight.
    const KILL = [
        { pattern: /\bA\.?I\.?\b/, label: "says AI" },
        { pattern: /y\s*combinator|\bYC\b/i, label: "Y Combinator" },
        { pattern: /claude/i, label: "Claude" },
        { pattern: /GPT/i, label: "GPT" },
        { pattern: /OpenAI/i, label: "OpenAI" },
        { pattern: /anthropic/i, label: "Anthropic" },
        { pattern: /\bLLMs?\b/, label: "LLM" },
        { pattern: /agentic/i, label: "agentic" },
        { pattern: /copilot/i, label: "Copilot" },
        { pattern: /gemini/i, label: "Gemini" },
    ];
    // A post is keyed by its first 200 chars, stable across LinkedIn re-renders.
    const condemned = new Map(); // key -> the kill label
    // Walks up from a text node to the post card that contains it.
    const cardOf = (textNode) => {
        const listItem = textNode.closest("[role='listitem']");
        if (listItem)
            return listItem;
        for (const selector of POST_CARD_SELECTORS) {
            const match = textNode.closest(selector);
            if (match)
                return match;
        }
        return null;
    };
    // Scan every post on screen and nuke any whose text hits the kill list.
    function scan() {
        let textNodes = [];
        for (const selector of POST_TEXT_SELECTORS) {
            textNodes = [...document.querySelectorAll(selector)];
            if (textNodes.length)
                break;
        }
        for (const textNode of textNodes) {
            if (textNode.closest(".lie-burst"))
                continue; // never re-judge wreckage
            const text = (textNode.innerText || "").trim();
            if (!text)
                continue;
            const key = text.slice(0, 200).toLowerCase();
            const card = cardOf(textNode);
            if (!card)
                continue;
            let label = condemned.get(key);
            if (label === undefined) {
                for (const rule of KILL) {
                    if (rule.pattern.test(text)) {
                        label = rule.label;
                        condemned.set(key, label);
                        break;
                    }
                }
            }
            if (label !== undefined) {
                card.dataset.lieVerdict = label; // the reason, visible in DevTools
                fx.nuke(card, key);
            }
        }
    }
    // Re-scan every 1.2 seconds, standing down while a show is playing.
    function tick() {
        if (!chrome.runtime || !chrome.runtime.id) {
            clearInterval(timer); // the extension was reloaded out from under us
            return;
        }
        if (fx.showing())
            return;
        scan();
        document.documentElement.dataset.lieKilled = String(condemned.size);
    }
    const timer = setInterval(tick, 1200);
    tick();
})();
