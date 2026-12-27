# The Blue Book cases

39 real UFO reports from 1947 to 1949, in two sets, taken from Project Blue Book, the US Air Force's old UFO files. They're for testing whether the detective reaches the same answer the Air Force did.

## Where they come from

The files are [on the Internet Archive](https://archive.org/details/ProjectBlueBook_1940s_case_files), marked as public domain. The conclusions come from the record cards and the [Air Force's own index](https://archive.org/details/ProjectBlueBookIndexes). Each case links to its scan.

The reports are short summaries of what the witnesses said, not quotes. Claude wrote them from the files. They leave out names and what the Air Force decided.

## How the first 20 were picked

The rule was written before reading any of the cases:

1. Sort the case files by name, then shuffle them with Python's `random.Random(1947)`.
2. Go down the list and take a case if it has a date, a time, a place, a description, and one clear conclusion.
3. Stop filling a group once it's full: 7 stars, planets, or Moon, 4 meteors, 3 balloons, 3 aircraft, and 3 unidentified.
4. Skip missing or unreadable files, hoaxes, vague conclusions, and second reports of the same event.
5. Never skip a case because the Air Force's answer looks wrong or the detective might miss it.

`order` is each case's place in the shuffled list, counting from 0. The detective wasn't run on any of them until all 20 were saved.

## What to keep in mind

- This measures agreement with the Air Force, not the truth. Some of its answers look shaky.
- The summaries were written knowing the official answer, so some bias could have slipped in.
- 20 cases is a small test, and the mix of groups was chosen, so it doesn't show how common each answer is.
- Three stars-and-planets cases don't name an exact object, so any star or planet counts.
- Two are Venus in broad daylight, which the sky checker couldn't list during the first run.
- Claude may have read about some of these cases during its training.

## How the detective did

It agreed with the Air Force on **7 of 20** cases, using Claude Haiku 5.5 on December 26, 2026. This was the first run, before any fixes, and it cost about 2 cents.

| What the Air Force said | Agreed |
|---|---|
| Star, planet, or Moon | 2 of 7 |
| Meteor | 0 of 4 |
| Balloon | 2 of 3 |
| Aircraft | 1 of 3 |
| Unidentified | 2 of 3 |

What went wrong:

- **It gave up too easily.** 7 of the 13 misses were "unexplained" when the Air Force had an answer.
- **It can't see Venus in daylight.** Venus was high in the sky for both daytime Venus cases, but the sky checker left it out. In one, the detective wrongly said no planets were up.
- **It named a Moon nobody could see.** The sky checker listed a Moon that was less than 1% lit and right next to the Sun.
- **It never guessed meteor.** One was a five-second streak and another a single flash. The other two don't sound much like meteors, so the Air Force could be wrong there.

Its average confidence was 54%, but it only agreed 35% of the time.

## After some fixes

The sky checker now lists Venus in daylight and leaves out a Moon that's too close to the Sun to see. The detective also got better instructions on what meteors, balloons, and aircraft look like, and on when to say "unexplained".

On the same 20 cases it then agreed on 12. **That's practice, not a real score**, because the fixes came from studying these cases. The second set below is for a fair one.

It still mixes up meteors and aircraft (1 of 4 meteors), and it got one case wrong that it had right before: the Moon in Limona, Florida.

## The second set

`blue_book_2.json` has 19 new cases for testing the fixes fairly. They were picked and saved after the fixes were done, before the detective had seen any of them.

They come from further down the same shuffled list, starting at 129, with the same rules and group sizes. Two things are different:

- Files already opened while picking the first set were left out, so nothing here could have shaped the fixes. "Opened" means more than 10% of the text had been looked at.
- There are 6 stars and planets instead of 7, because the unread files ran out.

Claude wrote these summaries too, knowing both the official answers and what the detective had gotten wrong before, so some bias is possible.

## The fair test

It agreed with the Air Force on **8 of 19** new cases, using Claude Haiku 5.5 on December 27, 2026. It was run once, and it cost about 3 cents.

| What the Air Force said | First run, before the fixes | Fair test, after the fixes |
|---|---|---|
| Star or planet (or Moon, first run only) | 2 of 7 | 3 of 6 |
| Meteor | 0 of 4 | 1 of 4 |
| Balloon | 2 of 3 | 3 of 3 |
| Aircraft | 1 of 3 | 1 of 3 |
| Unidentified | 2 of 3 | 0 of 3 |
| Total | 7 of 20 (35%) | 8 of 19 (42%) |

That's too close to say the fixes helped. The two runs used different cases, and one case either way is about 5 points. The 12 of 20 from practice didn't hold up.

What went wrong this time:

- **It says "aircraft" too often.** It called all three unidentified cases aircraft, and two of the meteors. The new instructions may have pushed it too far away from "unexplained".
- **It checked the wrong hour.** 11 of the reports name their clock, like Central Standard Time, and it looked an hour too early on 4 of them. One was a lucky match: at the time given in the Port O'Connor report, Venus had already set.
- **Two of the Air Force's answers don't fit the sky.** Jupiter never rose at Point Barrow that day, and Venus had already set at Camp Hood. These still count as misses, because the scoring rules were set beforehand.

Its average confidence was 53%, and it agreed 42% of the time.

The time zone problem has since been fixed. In a quick check on those 4 cases, it used the right clock every time. It now gets Venus in Richmond, Indiana, and loses the lucky match at Port O'Connor. The score above is still from before that fix.

These cases have been studied now, so any new fixes will need new cases for a fair test.

## Run it yourself

The full answers are in [`results/`](results/). The practice run ends in `-practice`, and the fair test ends in `-blue_book_2`. To run it again:

```bash
uv run python evals/score.py --out evals/results/another-run.json
```

For the second set, add `--cases evals/blue_book_2.json` and pick a new `--out` name.

The scoring rules were written before the first run. It has to name the same thing as the Air Force, and "unexplained" only counts for unidentified cases. Answers can change a little from run to run.
