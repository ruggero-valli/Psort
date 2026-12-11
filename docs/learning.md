# How Zenith learns

Zenith gives every paper of a list a score and sorts the list by it, highest first. The score is computed from
a few numbers that describe the paper: how much it resembles your library, who wrote it, and what it is about.
Before you rate anything, these numbers are combined with fixed weights. Once you have rated papers, Zenith
learns the weights from your ratings, and it retrains each time you open a new list.

## The language models

Zenith turns each paper's title and abstract into a list of 768 numbers, its *embedding*, with each of two
language models:

- **SPECTER2** (Allen Institute for AI; `allenai/specter2_base` with its *proximity* adapter) was trained on
  millions of scientific papers and their citations, to place papers close to the papers they cite. It is the
  better judge of "this paper is like the ones in your library". It reads `title[SEP]abstract`.
- **bge** (Beijing Academy of Artificial Intelligence; `BAAI/bge-base-en-v1.5`) is a general-purpose model, good
  at matching short queries to texts: Zenith uses it for search and keywords as well as for ranking. It reads
  `title. abstract`; keywords and searches are prefixed with the model's instruction for search queries.

The embedding is the model's output for its first token, scaled to length 1. The similarity of two papers is
then the cosine of the angle between their embeddings, which for vectors of length 1 is their dot product:
$\cos(x, y) = x \cdot y = \sum_i x_i y_i$. It is close to 1 for papers on the same subject and lower the more
they differ.

On Windows and Linux both models run on the CPU, compressed to 8-bit weights. On a Mac they run on the graphics
processor (GPU), through Apple's Core ML, with 16-bit weights (a download of their own, about 440 MB); if the GPU
fails, Zenith goes on with the CPU, and [Settings](pages.md#settings) can keep them on the CPU. Once you have rated a few hundred papers, bge alone ranks about as well as both together, so you can switch
SPECTER2 off in [Settings](pages.md#settings): half the download, twice as fast.

## Before you rate anything

**Similarity to your library.** For a paper $p$ and a model $m$, Zenith takes the 20 papers of your library
most similar to $p$ and averages their similarity:

$$
k_m(p) = \frac{1}{20} \sum_{q \,\in\, \text{20 nearest}} \cos\big(e_m(p),\, e_m(q)\big)
$$

where $e_m$ is the embedding by model $m$, and a paper that is itself in your library does not count as its own
neighbour. Averaging over the nearest 20 lets a paper score high when it matches one corner of your interests,
however small that corner is in your library. Papers you starred count as part of your library here.

**Keywords.** For each keyword, Zenith computes the bge similarity between the keyword and every paper of the
list, and subtracts its median over the list, so that only papers matching the keyword better than the list's
typical paper gain anything. Negative values count as 0. The keyword score $u(p)$ is the sum over your keywords.

**The score** adds the three, each first standardised over the list (minus its mean, divided by its standard
deviation, written $z$), so that they are on the same scale:

$$
s(p) = z\big(k_\text{SPECTER2}(p)\big) + z\big(k_\text{bge}(p)\big) + \tfrac12\, z\big(u(p)\big)
$$

This is why adding a library is the best first step. With a library of a few hundred papers, most papers you
want to read are already in the top tenth of the list. Authors do not enter this score: until Zenith has learned
from your ratings, they only appear in the line under the title that explains a paper's position.

## From your ratings

After rating some papers, Zenith trains a model on your ratings and uses its score in place of the one above. It retrains every time you open a new list and your ratings or your library changed.

### What the model looks at

Each paper is described by a vector $x(p)$ of 1544 numbers:

- **Library similarity**, $k_\text{SPECTER2}$ and $k_\text{bge}$ as above (2 numbers). Here the library is your
  imported papers only; your stars count among the ratings.
- **Authors** (6 numbers). Authors are matched by family name and first initial, ignoring case and accents; of
  lists of more than 25 authors, the first 20 and the last 5 count. With $n_a$ the number of papers by author
  $a$ in your library (not counting this paper), Zenith takes $\log(1+n_a)$ of the author with the most papers, of the
  first author and of the last author, and $\log(1 + \text{number of authors with } n_a > 0)$. The logarithm
  makes an author's 2nd paper in your library matter more than their 50th. The last two numbers come from your
  ratings: the average tier of the *other* papers you rated that share an author with this one, on a scale from
  −1 (not for me) to +2 (to read), weighted by age as below and pulled towards 0 when there are few of them;
  and $\log(1 + \text{their number})$. A paper's own rating never enters its features.
- **Content**: the two embeddings themselves (2 × 768 numbers).

The first eight numbers are standardised (minus their mean, divided by their standard deviation, over up to
3000 arXiv papers in your database).

The score is a weighted sum of these numbers, one weight $w_j$ per number:

$$
s(p) = w \cdot x(p) = \sum_{j=1}^{1544} w_j\, x_j(p)
$$

Learning means choosing the weights. The weights of the embeddings describe directions in the space of topics,
so the model learns, for example, that you read everything on a topic even when your library has little of it,
or that you skip a topic your library is full of.

### Comparisons

Every paper you rated has a tier $t$: 1 not for me, 2 neutral, 3 interesting, 4 to read (a star overrides a
vote). It belongs to the list you rated it in. Two papers $a$ and $b$ of the same list with $t_a > t_b$ give
one comparison: $a$ should be above $b$. Papers in the same tier give none, and papers of different lists are
never compared. Papers you did not reach in a list are not used.

The model turns the difference of two scores into the probability that it puts $a$ above $b$:

$$
P(a \text{ above } b) = \sigma\big(s(a) - s(b)\big), \qquad \sigma(d) = \frac{1}{1 + e^{-d}}
$$

$\sigma$ goes from 0 to 1: equal scores give ½, a score far above the other gives nearly 1.

### The loss

Training finds the weights that minimise

$$
L(w) = \tfrac12 \lVert w \rVert^2 \;+\; 2C \sum_{a \text{ above } b} \omega_{ab} \,\Big(-\log P(a \text{ above } b)\Big)
$$

- $-\log P$ is the penalty of one comparison (the logistic loss, or cross-entropy): close to 0 when the model
  puts $a$ clearly above $b$, 0.69 when it cannot tell them apart, and growing in proportion to $s(b) - s(a)$
  when it puts them the wrong way round.
- $\omega_{ab}$ is the weight of the comparison. A list is read from the top and may be abandoned early, so a
  paper to read that sinks costs more than an uninteresting one that rises. Each tier has a gain $g$ = 0, 1, 3,
  7 for tiers 1 to 4 ($g = 2^{t-1} - 1$), and $\omega_{ab} = g(t_a) - g(t_b)$, times the age factor of the next
  section: "to read" above "not for me" weighs 7, "neutral" above "not for me" 1.
- $\tfrac12 \lVert w \rVert^2 = \tfrac12 \sum_j w_j^2$ is needed to keep the weights small, and prevent overfitting. $C = 0.1$ sets the balance: a larger $C$ follows the ratings more closely.

$L$ has a single minimum, which Zenith finds with Newton's method.

## Changing interests

Older ratings count less: a comparison's weight is multiplied by $2^{-\Delta / h}$, where $\Delta$ is the age in
days of the more recent of its two ratings and $h$ is the *half-life*, after which a rating counts half. Zenith
trains two models on the same comparisons: one with $h$ = 730 days, for your lasting interests, and one with $h$
= 60 days, to follow what you are working on now. The final score is their average,
$s = \tfrac12\, s_\text{long} + \tfrac12\, s_\text{short}$. You can change the two half-lives and the share of
the short one in [Settings](pages.md#settings).

## Exploring

If Zenith only showed you what it already ranks high, it could never notice papers it ranks too low. So every
tenth position (the 10th, the 20th, …) holds a paper drawn at random from much lower in the ranking, marked
*exploring*: for position $k$, from the papers ranked at $2k + 20$ or below; further down the list, where no
paper is that deep any more, from the lower half of the papers not yet placed. Your rating of it is the most
informative one: rate it like any other.

## Is it working?

The [Stats](pages.md#stats) page shows where the papers of each tier landed in each list. Over the first weeks,
the stars should move towards the top. Its charts measure this in three ways, each list with a range that holds
the true value with 90 % confidence:

- **Pairs in the right order**: of the pairs of papers you rated in different tiers, the share in which the
  better paper was placed higher (exploring papers left out). The range comes from drawing the rated papers of
  the list again, with replacement, 1000 times (a bootstrap) and taking the middle 90 % of the shares.
- **★ papers in the top 10 %** (or 5 %, 20 %): $k$ of your $n$ ★ papers of a list ranked in its first 10 %. The range is the
  Wilson interval of $k/n$, which stays sensible for small $n$: 4 out of 4 gives 60–100 %.
- **Depth of the last ★ paper**: the rank $d$ of the deepest of your $k$ ★ papers, as a share of the list. The
  good papers reach at least that deep; if the $k$ ★ papers were spread at random over the first $D$ of the
  list, $D$ would be below $d / 0.1^{1/k}$ with 90 % confidence, which is the top of the range. With one ★ paper
  the range is wide; with twenty it is narrow.

The line pools the last three lists that have the measure: their pairs or ★ papers together, or for the depth,
the average. For numbers, the command `zenith-papers evaluate`
([Command line](command-line.md#the-model)) measures the ranking on your own ratings.
