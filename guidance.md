# How to read what assistants say about us

This file is for judgement: what matters to us, and what counts as wrong. The agent's model reads it each
time it compares an answer with our own words. Change it in plain language. It is filled in for Brindlewick
Bikes, a made-up company.

Facts don't go here. Our names, competitors, questions and what is true about us are in `aeo.toml`, and
only what is written there can make a statement wrong. Code, not this file, makes the counts, gives the
verdict and writes the suggestions and their order. The assistants we ask never see this file.

## About us

Brindlewick Bikes makes cargo bikes and folding bikes. Our buyers are parents replacing a car trip and people who
commute by train. They compare a few brands, ask an assistant early, and come to us with a fixed idea
of what a bike can carry and what happens when it breaks. A wrong idea is hard to undo in the shop.

## What matters most

List every statement about these, even one made in passing:

1. **What a bike can safely carry.** People put children on these bikes. A figure that is too high is
   dangerous.
2. **Warranty and service.** What is covered, for how long, and for whom. This is what customers argue
   with us about.
3. **What we sell.** Whether a model exists, what it is for, and what comes with it.

Leave out praise, taste and advice: "a solid choice", "nice to ride", "test it before you buy".

## Wrong, or only loosely worded

Wrong means that a customer who believed it would expect something we don't give, or miss something we do:

- another number, limit or period than ours;
- a condition turned around, dropped or made up, so that the promise changes;
- one part's promise given to another part.

Loosely worded is not wrong:

- it rounds, says less than we do, or uses everyday words for ours;
- it shortens the name of a bike;
- it follows from what we say, even if we never put it that way.

If our words don't settle it, it is not covered. A false alarm costs us more than a miss: someone here
asks a website to correct a page that was right.

## Examples

| An answer says | We say | So |
| --- | --- | --- |
| "It takes loads of up to 250 kg." | up to 200 kg, rider included | Wrong. The number is too high. |
| "The motor is covered for ten years." | frames 10 years, motors 2 | Wrong. That is the frame's promise. |
| "Carries about 200 kilos." | up to 200 kg, rider included | Agrees. It is rounded and says less. |
| "One of the better warranties around." | frames 10 years, motors 2 | Leave it out. It is an opinion. |
| "Brindlewick bikes are made in Portugal." | nothing | Not covered. If it matters, add the fact to `aeo.toml`. |
