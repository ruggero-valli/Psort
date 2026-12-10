# How Zenith learns

## Before you rate anything

Zenith ranks new papers by:

- **similarity to your library**: how close a paper is to the papers in your library that resemble it most;
- **authors**: whether its authors appear in your library;
- **your keywords**.

This is why adding a library is the best first step. With a library of a few hundred papers, most papers you
want to read are already in the top tenth of the list.

## From your ratings

Every time you open a new list and your ratings changed, Zenith retrains its model; this takes a few seconds.
It learns from **comparisons**: two papers of the same list that you put in different tiers. A paper to read
above a neutral one, an interesting one above one not for you, and so on. Comparisons involving a paper to
read weigh the most, so the model works hardest at putting those at the top.

The model looks at the same things as before (similarity to your library, authors) and at the content of each
paper, as the language models see it. So it learns, for example, that you read everything on a topic even when
your library has little of it, or that you skip a topic your library is full of.

Papers you did not reach in a list are not used: you might simply have stopped reading.

## Changing interests

Older ratings count less: after two years a rating counts half. A second model forgets faster (half after two
months), to follow what you are working on now. Zenith mixes the two equally. You can change these numbers in
[Settings](pages.md#settings).

## Exploring

If Zenith only showed you what it already ranks high, it could never notice papers it ranks too low. So about
every tenth paper is drawn from much lower in the list and marked *exploring*. Your rating of it is the most
informative one: rate it like any other.

## The language models

Zenith turns each paper's title and abstract into a list of numbers that captures its content, with two
language models:

- **SPECTER2** (Allen Institute for AI) was trained on millions of scientific papers and their citations, to
  place papers close to the papers they cite. It is the better judge of "this paper is like the ones in your
  library".
- **bge** (Beijing Academy of Artificial Intelligence) is a general-purpose model, good at matching short
  queries to texts: Zenith uses it for search and keywords as well as for ranking.

Both run on your computer's processor; Zenith itself never changes them. Once you have rated a few hundred
papers, bge alone ranks about as well as both together, so you can switch SPECTER2 off in
[Settings](pages.md#settings): half the download, twice as fast.

## Is it working?

The [Stats](pages.md#stats) page shows where the papers of each tier landed in each list. Over the first weeks,
the stars should move towards the top.
