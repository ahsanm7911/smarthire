# Speech-to-text evaluation

Target (proposal): English WER ≤ 10%. WER = (substitutions + deletions + insertions) / reference words,
after lower-casing and removing punctuation (Urdu: Arabic letter variants and diacritics folded).
RTF = processing time / audio length (0.5 = transcribes twice as fast as real time).

| Machine | Engine | Set | Clips | WER | Median s/clip | RTF | Filler recall | Filler precision |
|---|---|---|---|---|---|---|---|---|
| haris-ThinkPad-T480 · x86_64 (2026-11-26) | medium · cpu · int8 · beam 1 | FLEURS · en | 10 | **4.2%** | 9.52 | 1.198 | – | – |
| haris-ThinkPad-T480 · x86_64 (2026-11-26) | medium · cpu · int8 · beam 1 | FLEURS · ur | 10 | **28.8%** | 16.39 | 1.659 | – | – |
| haris-ThinkPad-T480 · x86_64 (2026-11-26) | small · cpu · int8 · beam 1 | FLEURS · en | 50 | **7.2%** | 3.46 | 0.415 | 100% | 50% |
| haris-ThinkPad-T480 · x86_64 (2026-11-26) | small · cpu · int8 · beam 1 | FLEURS · ur | 50 | **38.1%** | 4.86 | 0.561 | – | 0% |

FLEURS is read speech without fillers, so filler columns apply to the real recordings only.

## Sample transcripts

**medium · FLEURS · en**
- ref: However, due to the slow communication channels, styles in the west could lag behind by 25 to 30 year.
  - hyp: However, due to the slow communication channels, styles in the West could lag behind by 25 to 30 years.
- ref: All nouns, alongside the word Sie for you, always begin with a capital letter, even in the middle of a sentence.
  - hyp: All nouns alongside the word safe for you always begin with a capital letter, even in the middle of a sentence.
- ref: To the north and within easy reach is the romantic and fascinating town of Sintra and which was made famous to foreigners after a glowing account of its splendours recorded by Lord Byron.
  - hyp: To the north and within easy reach is the romantic and fascinating town of Sintra, and which was made famous to foreigners after a glowing account of its splendors recorded by Lord Byron.

**medium · FLEURS · ur**
- ref: ان کے دور میں خفیف تلوُّث ایزا مسئلہ نہیں تھا جیسا کہ وہ آج ہے۔ ان کی سکونت ایسے شہروں یا حوزات میں ہے جہا ں تک بآسانی پہنچا جا سکتا ہے بہ نسبت ان مقامات کے جو ماڈرن زمانے میں تعمیر کئے گئے۔
  - hyp: ان کے دور میں خفید تلوز ایزا مسئلہ نہیں تھا جیسا کہ وہ آج ہے۔ ان کی سکونت ایسے شہروں یا حوزات میں ہے جہاں تک بہسانی پہنچا جا جا سکتا ہے، برنسبت ان مقامات کے جو موڈرن زمانے میں تعمیر کی گئے۔
- ref: فلپائنی فوٹوگرافروں کے ساتھ چھےاغوا شدگان کو جلد رہا کر دیا گیا تھا، جِن میں بچّے اور بُوڑھے شامل تھے۔
  - hyp: فیلپائنی فورٹوگرافروں کے ساتھ، چھے اگوہ شدگان کو جل رہا کر دیا گیا تھا، جن میں بچی اور بوڑے شامل تھے۔
- ref: اس کے لانبے جبڑوں میں 70 سے زیادہ استرے سے تیز دانت جڑے تھے اور اسی کے ساتھ اس کے منہ کے تالو میں دانتوں کی ایک مزید لڑی تھی۔ اس کے معنی یہ ہیں کہ اس کے راستہ میں آنے والی کوئی شے اس سے بھاگ نہیں سکتی۔
  - hyp: اس کے لامبے جھبڑوں میں، 70 سے زیادہ استرے سے تیستان چوڑے تھے اور اس کے ساتھ اس کے موکے تالوے میں داتوں کی ایک مزید لڑی تھی۔ اس کے معینی یہ ہے کہ اس کے راستے میں آنے والا کوئی شے اس سے بھاگ نہیں سکتی۔

**small · FLEURS · en**
- ref: However, due to the slow communication channels, styles in the west could lag behind by 25 to 30 year.
  - hyp: However, due to the slow communication channels, styles in the West could lag behind by 25 to 30 years.
- ref: All nouns, alongside the word Sie for you, always begin with a capital letter, even in the middle of a sentence.
  - hyp: All nouns alongside the world say for you always begin with a capital letter, even in the middle of a sentence.
- ref: To the north and within easy reach is the romantic and fascinating town of Sintra and which was made famous to foreigners after a glowing account of its splendours recorded by Lord Byron.
  - hyp: To the north, and within easy reach, is a romantic and fascinating town of Cintra, and which was made famous, to foreigners after a glowing account of its splendor is recorded by Lord Byron.

**small · FLEURS · ur**
- ref: ان کے دور میں خفیف تلوُّث ایزا مسئلہ نہیں تھا جیسا کہ وہ آج ہے۔ ان کی سکونت ایسے شہروں یا حوزات میں ہے جہا ں تک بآسانی پہنچا جا سکتا ہے بہ نسبت ان مقامات کے جو ماڈرن زمانے میں تعمیر کئے گئے۔
  - hyp: ان کے دور میں خفیب تلویس ایسا مسئلہ نہیں تھا جیسا کہ وہ آج ہے۔ ان کی سقونت ایسا شہروی اور حوزات میں ہے جہاں تک بہسانی پہنچا جا سکتا ہے، بنسپتین مقامات کے جو مادرن زمانے میں تعمیر کی گئے گئے۔
- ref: فلپائنی فوٹوگرافروں کے ساتھ چھےاغوا شدگان کو جلد رہا کر دیا گیا تھا، جِن میں بچّے اور بُوڑھے شامل تھے۔
  - hyp: پینی فورٹو گرافروں کے ساتھ، چھے اگوہ شدگان کو جل رہا کر دیا گیا تھا۔ چھن میں بچوں اور بڑے شاہوں ملتے۔
- ref: اس کے لانبے جبڑوں میں 70 سے زیادہ استرے سے تیز دانت جڑے تھے اور اسی کے ساتھ اس کے منہ کے تالو میں دانتوں کی ایک مزید لڑی تھی۔ اس کے معنی یہ ہیں کہ اس کے راستہ میں آنے والی کوئی شے اس سے بھاگ نہیں سکتی۔
  - hyp: اس کے لام بے جھبڑوں میں، ستر سے زادہ اثر سے تیستان چھوڑے تھے۔ اور اس کے ساتھ اس کے مو کے تالوے میں داتوں کی ایک مزید لڑی تھی۔ اس کے معایہ نے یہ ہے کہ اس کے راستے میں آنے والا کوئی شے اس سے بھاگ نہیں سکتی۔

