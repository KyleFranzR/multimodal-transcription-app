"""Word lists for punctuation and capital letters, in English and Filipino. text_format.py applies them.

Everything is lower-case, as the speech model writes it. Lists of phrases are separated by commas, lists of
single words by spaces. Names are in proper_nouns.txt. To change a rule without editing this file, put the key in
the "punctuation" block of caecus/models/settings.json; its value replaces the whole list.
"""


def _words(text):
    return text.split()


def _phrases(text):
    return [" ".join(phrase.split()) for phrase in text.split(",")]


RULES = {
    "enabled": True,
    "capitalize": True,  # first letter of the sentence
    "fix_pronoun_i": True,  # English "i", "i'm" -> "I", "I'm"
    "end_punctuation": ".",  # added only if the sentence has no ending mark; "" for none
    "question_punctuation": "?",
    "exclamation_punctuation": "!",

    # ==== Questions ====
    # Ignored when looking at how a sentence starts ("so what do you think").
    "question_skip_leading": _words(
        "so and but then well okay ok um uh oh hey hi hello yes no sorry please also anyway "
        "tapos at eh sige teka hoy uy pero kaya o oo opo naku"),

    # ---- Filipino ----
    "question_starters": _words(
        "ano anong ano'ng anu-ano anu-anong sino sinong sinu-sino saan saang nasaan kailan kelan bakit ba't paano "
        "papaano paanong ilan ilang magkano alin aling alin-alin gaano gaanong kanino kaninong nakanino kumusta "
        "kamusta musta"),
    # These are questions even without "ba" when they start a sentence.
    "question_phrases": _phrases("gusto mo, gusto mong, gusto niyo, gusto ninyo, gusto nyo, kilala mo, sa tingin mo, "
                                 "sa tingin ninyo, sa tingin niyo, sa palagay mo, sa palagay ninyo, sa palagay niyo"),
    # "sa anong oras", "para saan", "hanggang kailan": a word from here, then a starter from above.
    "question_prepositions": _words("sa para mula hanggang tungkol gawa taga mga nang noong"),
    "question_particles": _words("ba bang diba"),
    # After this word a particle belongs to a reported question: "hindi ko alam kung pupunta ba siya".
    "reported_question": _words("kung"),
    # At the end of a sentence, with a comma in front: "Masarap, hindi ba?"
    "question_tags": _phrases("hindi ba, hindi po ba, di ba, di po ba, diba, tama ba, huh"),
    "question_tags_filipino": _phrases("no"),  # only when the sentence has Filipino words: "Mainit, no?"

    # ---- English ----
    # "to what degree is ..."
    "question_wh_prepositions": _words("for to with at in from by of on since about"),
    "question_wh": _words("what which who whom whose where when why how"),
    "question_aux": _words(
        "is are was were am do does did have has had can could will would shall should may might must"),
    "question_negative_aux": _words(
        "isn't aren't wasn't weren't don't doesn't didn't won't wouldn't can't couldn't shouldn't haven't hasn't "
        "hadn't ain't"),
    # Starting with one of these is a question whatever follows ("is dinner ready"). The others need a subject.
    "question_aux_always": _words("is are was were am does did has can could will would isn't aren't wasn't weren't "
                                  "doesn't didn't hasn't haven't"),
    "question_subjects": _words(
        "i you he she it we they there this that these those anyone anybody everyone everybody someone somebody "
        "anything everything nobody"),
    "question_determiners": _words("the a an my your his her its our their any all some"),
    # "how much", "when exactly", "what about": question even without an auxiliary.
    "question_wh_follow": _words("much many long old far often about else come exactly not"),
    # Who a tag can ask about: "..., are you", but not "... to do that".
    "question_tag_subjects": _words("i you he she it we they"),
    # "Pass me the salt, would you?", "Let's go, shall we?"
    "question_tag_requests": _phrases("shall we, will you, would you, could you, can you"),
    # "so do i", "neither did he": not a question, although the word order is the same.
    "not_question_after": _words("so nor neither than as now here there to who what where how why"),

    # ==== Exclamations ====
    "exclamation_words": _words(
        "wow ouch yay hooray hurray congratulations congrats bravo naku nako aray grabe yehey mabuhay"),
    "exclamation_max_words": 6,  # for the words above
    "exclamation_phrases": _phrases(  # any length
        "what a, what an, happy birthday, happy new year, happy anniversary, happy holidays, merry christmas, "
        "maligayang kaarawan, maligayang pasko, maligayang bati, maligayang pagdating, manigong bagong taon"),
    "exclamation_alone": _words("help fire stop tulong sunog saklolo"),  # only when it is the whole sentence
    # "kay ganda", "anong saya": how + this quality. ("Ang ganda mo" is more often written with a full stop.)
    "exclamation_qualities": _words(
        "ganda gandang sarap sarap-sarap bilis lakas laki laking galing saya sayang init lamig bait cute dami "
        "daming tagal taas baho kapal hirap sakit lungkot tamis pangit liit tanga bobo talino gwapo guwapo linis "
        "dumi ingay tapang yabang kulit bango lalim layo mahal"),

    # ==== Commas ====
    # After these at the start of a sentence, when more words follow ("Yes, I know.").
    "comma_after_initial": _phrases(
        "yes, yeah, yep, nope, okay, ok, well, oh, hello, hi, hey, however, therefore, meanwhile, moreover, "
        "furthermore, nevertheless, anyway, actually, honestly, basically, unfortunately, fortunately, luckily, "
        "finally, suddenly, of course, for example, for instance, in fact, by the way, on the other hand, "
        "in addition, as a result, in other words, in my opinion, to be honest, first of all, at last, after all, "
        "generally speaking, frankly speaking, excuse me, come on, good morning, good afternoon, good evening, "
        "good night, wow, sorry, "
        "oo, opo, oho, sige, uy, hoy, naku, aba, tara, pasensya na, pasensiya na, pakiusap, halimbawa, samakatuwid, "
        "gayunpaman, gayunman, samantala, sa katunayan, sa totoo lang, ang totoo, sa madaling salita, "
        "sa kabilang banda, sa ngayon, sa wakas, sa kasamaang palad, sa kabutihang palad, higit sa lahat, "
        "una sa lahat, magandang umaga, magandang hapon, magandang gabi, magandang tanghali, magandang araw"),
    # Small words that belong to the phrase before them: "Sa totoo lang po, ...", "Oo nga, ..."
    "comma_enclitics": _words("po ho nga naman"),
    # No comma when the phrase continues with one of these ("sorry for the delay", "magandang umaga sa inyo").
    "comma_not_before": _words(
        "and or but to of for about at in on with if done then again enough sa ng na ang at ay si kay rin din "
        "lang ba"),
    # These openers only get a comma in front of a new clause ("However hard it is, ..." has none here).
    "comma_only_before_clause": _words("however well sorry finally suddenly after all at last"),
    "greetings": _phrases(
        "hello, hi, hey, good morning, good afternoon, good evening, good night, magandang umaga, magandang hapon, "
        "magandang gabi, magandang tanghali, magandang araw, uy, hoy"),
    # Who is greeted, besides names: "Hi everyone, welcome back."
    "greeted": _words("everyone everybody guys class sir ma'am mam madam folks friends all there lahat"),
    # People who are spoken to, besides names, when a question follows: "Ma, bakit wala siya?"
    "called": _words("ma pa nay tay inay itay mama papa mommy daddy mom dad sir ma'am doc kuya ate boss guys"),
    # In front of these words, when at least two other words come first.
    "comma_before": _words("pero ngunit subalit datapwat"),
    # The same, but only when a new clause follows ("but he left", not "nothing but trouble").
    "comma_before_clause": _words("but"),
    "comma_not_after": _words(
        "nothing anything everything everyone everybody anyone anybody nobody none one choice all"),
    "clause_starters": _words(
        "i you he she it we they there this that these those the my your his her its our their no nobody nothing "
        "when if what who how why even still then now i'm i'll i've i'd you're you'll you've he's he'll she's "
        "she'll it's it'll we're we'll we've they're they'll they've that's there's"),
    "comma_before_final": _words("please"),  # "Come here, please."
    "comma_not_before_final_after": _words("to not and"),  # "He is hard to please."
    # "If it rains, we stay": a sentence that starts with one of these gets a comma where the main clause starts.
    "subordinators": _phrases(
        "if, when, although, though, because, since, while, unless, whenever, once, after, before, even if, "
        "even though, as soon as, as long as"),
    # A pronoun after one of these does not start the main clause ("if you think he is right").
    "subordinate_continues": _words(
        "that if when what who which where how why whether while because since after before until than as and or but "
        "think thinks thought know knows knew say says said believe hope wish sure tell told all everything thing "
        "way time like for to with of at in on from about let make made see saw hear heard feel afraid glad sorry "
        "is was are were do does did can could will would should have has had one ones only first place person people "
        "man woman things then yet"),

    # ==== Capital letters ====
    "builtin_proper_nouns": True,  # proper_nouns.txt
    "proper_nouns": [],  # more names; written as given, or with capitals if given in lower-case
    "proper_nouns_file": "",  # a file like proper_nouns.txt, relative to caecus/models/
    # The word after these is a person's name, even one that is in no list ("si Liway", "kina Ben at Joy").
    "person_markers": _words("si ni kay"),
    "person_markers_plural": _words("sina nina kina"),
    # ... except for these ("ni hindi", "kay ganda").
    "not_person": _words(
        "ang ng sa na pa po ba mga at isa isang hindi wala walang kahit sino sinong sinuman ano anong anuman minsan "
        "kailan kailanman katiting kaunti konti masyadong masyado kanino saan paano ganda gandang sarap sarap-sarap "
        "tagal laki lakas bilis dami daming hirap layo init lamig bait saya lungkot tamis alat pait taas bigat dali "
        "buti haba mahal bango ito iyon iyan ako ikaw siya aking iyong kanyang kaniyang ating aming inyong kanilang "
        "pinsang"),
    # Capitalised in front of a name ("Kuya Ben", "President Marcos") and after a person marker ("si Nanay").
    "titles": _words(
        "mr mrs ms dr mister doctor professor prof president senator governor mayor captain king queen prince "
        "princess saint uncle aunt attorney engineer engr gng bb ginoong ginang binibining pangulong senador "
        "gobernador alkalde kapitan doktor doktora propesor atty kuya ate tito tita lolo lola mang aling nanay tatay "
        "inay itay mama papa padre"),
    # The word after these is always a name.
    "titles_before_any_name": _words("mr mrs ms mister engr atty gng ginoong binibining"),
    # Capitalised after a name: "Harvard University", "Taft Avenue".
    "place_types": _words("city university avenue street boulevard island islands"),
    # Words that are only sometimes a name: capitalised after one of the words listed ("in May", "tuwing Linggo").
    "names_in_context": {
        "may": _words("in since until early late mid of every next last"),
        "march": _words("in since until early late mid of every next last"),
        "linggo": _words("tuwing noong"),
        "hapon": _words("bansang"),
    },

    # ==== Optional English punctuation and casing model ====
    # sherpa-onnx online punctuation: a folder with model.int8.onnx and bpe.vocab, relative to caecus/models/ or
    # absolute. "" = off. It is English only, so a sentence with any word below is left to the rules above.
    "model_dir": "",
    "model_num_threads": 1,
    "skip_model_if_words": _words(
        "ang ng mga sa ay si ni nina sina kay ko mo niya namin natin ninyo nila ako ikaw siya kami tayo kayo sila ito "
        "iyan iyon dito diyan doon hindi po opo naman kung kapag dahil pero ngunit para wala mayroon meron ano sino "
        "saan kailan bakit paano daw raw yung yan ba na pa ka"),
}
