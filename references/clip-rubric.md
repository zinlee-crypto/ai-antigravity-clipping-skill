# Clip rubric - how the agent picks moments

The agent reads the whole transcript and lists 8 to 12 candidate moments.
Each candidate must pass every hard gate, then it is scored out of 100.

## Hard gates (fail one, the moment is out)

- The first sentence makes sense with no context. No "like I said", no pronoun
  pointing at somebody the viewer has never seen introduced.
- It holds ONE complete idea, from its start to a real ending.
- It is not an intro, outro, sponsor read, housekeeping, or long crosstalk
  where two people talk over each other.
- It contains no music or footage the user does not own or have permission for.

## Score (100 points)

| Criterion | Points |
|---|---|
| Hook in the first 3 seconds | 25 |
| Stands alone for a stranger | 20 |
| Payoff or turn (something lands, flips, or pays off) | 20 |
| Emotion and energy | 15 |
| Specifics: numbers, names, a story | 10 |
| Strong last line | 10 |

- 70 and up: ships (recommend it)
- 55 to 69: a maybe, show it to the user as a maybe
- Below 55: dropped, and say why in one line

## Length and spread

- Default 25 to 45 seconds. 60 seconds at most.
- Up to 90 seconds only for a story scoring 85 or more.
- Clips with any third-party music or footage stay at 60 seconds or less
  (longer Shorts with a Content ID claim get blocked on YouTube).
- No overlapping clips. Spread picks across the whole video, one per sub-topic.
- If the video has fewer strong moments than the user asked for, say so and
  offer the best ones. Never pad the list with weak material.

## Worked example (from a public-domain NASA interview)

- "Training for zero surprises" moment: hook 23, standalone 19, payoff 18,
  emotion 13, specifics 8, ending 7 = **88, ships**
- An abstract stretch opening with "And so...": hook 6, standalone 8,
  payoff 10, emotion 8, specifics 9, ending 7 = **48, dropped**
