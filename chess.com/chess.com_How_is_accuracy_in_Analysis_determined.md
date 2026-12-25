# How is accuracy in Analysis determined?

Learn how CAPS2 impacts your accuracy score on Chess.com and understand how the system works.

June 21, 2025

Each game review shows you an accuracy score and classifies all of your moves. But how are the accuracy and classifications decided?

## Accuracy scores

Accuracy is a measurement of how closely you played to what the computer has determined to be the best possible play against your opponent's specific moves. The closer you are to 100, the closer you are to 'perfect' play, as determined by the engine.

![Accuracy on a Chess.com game]

## CAPS and CAPS2

**Chess.com's Accuracy score is now powered by 'CAPS2,'** an improved version of the original Chess.com 'CAPS' (Computer Accuracy Precision Score) algorithm.

**Moves are still compared against the top engine recommendations, but the math on how these are calculated has changed.** Why? Well, most chess players - even low-rated ones - make a lot of the best moves!

Previously, CAPS (v1) looked to create a 0-100 band within the normal human player range. So, scoring perhaps 40% 'Best' moves, which is very low, was equal to single digits on CAPS. And, scoring a very high number of 'Best' moves, but not a perfect game, was often rated 99.9 on CAPS, even though it wasn't played perfectly.

This made some people feel bad (on the low end), and led to a lot of cheating allegations (on the high end). **The new Accuracy scores, based on CAPS2, replicate the feeling of being graded on a test in school.**

You will notice that the majority of scores now fall mostly between 50 and 95, which provides a more intuitive understanding of how accurately you played in your game.

The image below shows Accuracy scores from CAPS and CAPS2 for players rated between 1000 and 1500.

### Figure 1: Accuracy scores for players rated between 1000 and 1500

**Chart type:** line chart, two curves. **X-axis:** Accuracy Score (0-100, ticks every 20). **Y-axis:** Percent of Games (0-25%, ticks every 5%). **Population:** players rated 1000-1500.

**Series:**
- **CAPS** (blue): broad, flat distribution across the whole range. Starts near 0.5% at score ~5, rises slowly (~3% at 20, ~4% at 40, ~5% at 60), then climbs to a single peak of ~11% at score ~92 before falling to ~9% at ~97.
- **CAPS2** (red): narrow, school-grade-like distribution centered high. Near 0% from score 0 to ~35, rises past ~5% at ~62, reaches a sharp peak of ~20.5% at score ~83, then falls steeply to ~4% at ~97. Almost no mass below ~45.

**Key takeaways:** CAPS2 concentrates most games between roughly 60 and 95 with a peak around 83, whereas CAPS spreads games across the full 5-97 range. The two curves cross at about score 63 (at ~5%) and again near score 93.

**Approximate data (read off the chart):**

| Accuracy Score | CAPS (% of games) | CAPS2 (% of games) |
|----------------|-------------------|--------------------|
| 5              | 0.5               | 0.0                |
| 10             | 2.0               | 0.0                |
| 20             | 3.0               | 0.0                |
| 30             | 3.2               | 0.0                |
| 40             | 4.0               | 0.1                |
| 50             | 4.5               | 0.8                |
| 60             | 5.0               | 3.5                |
| 65             | 5.5               | 6.0                |
| 70             | 6.3               | 11.0               |
| 75             | 7.0               | 16.5               |
| 80             | 7.8               | 20.0               |
| 83             | 8.5               | 20.5               |
| 85             | 9.0               | 19.0               |
| 90             | 10.5              | 13.5               |
| 92             | 11.0              | 10.0               |
| 95             | 10.0              | 6.0                |
| 97             | 9.0               | 4.0                |

See also: How does Game Review work?