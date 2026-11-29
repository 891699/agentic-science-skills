# 追问清单（材料缺失时）

Questions to send to the author when the material does not settle an element. Each carries
the reason it matters, so the answer can be checked rather than trusted.

## Always ask when the row is `unavailable`

- **Seeds**: which random seed produced the reported run, and was any run averaged? Without
  it the number cannot be reproduced or compared.
- **Split version**: which split (train/dev/test, and the version) do these numbers come
  from? A score without a split is not comparable.
- **Preprocessing**: what tokenisation, casing and normalisation ran before the model saw the
  text? Two papers reporting the same architecture often differ only here.
- **Checkpoint**: is the reported number from the final checkpoint or from the best epoch
  selected on the dev set? The two answer different questions.
- **Hardware**: which device, how many, and how long? This bounds whether the result can be
  repeated at all.

## Ask when two materials disagree

- Which of the two values is authoritative: the config file or the paper text? State both,
  then let the author pick.
- Is the difference a version change (the code moved after the paper was written) or an error?

## Ask before stating a derived number

- Which inputs should the derived value use? Confirm the formula, then state it as computed
  from those inputs, not as a reported result.
