// The hero replay: a question is typed, the answer appears with citation numbers, and the
// quoted words in each source are highlighted. Sample documents only; nothing is sent anywhere.
(() => {
  const EXAMPLES = {
    holiday: {
      question: "How many days of paid holiday do we get?",
      answer: [
        ["Everyone gets 25 days of paid holiday a year", 1],
        [", and up to five unused days can be carried into the next year", 2],
        [".", 0],
      ],
      sources: [
        {
          ref: "Employee handbook, page 12",
          before: "In addition to public holidays, ",
          quote: "every employee receives 25 days of paid holiday each year",
          after: ", accrued monthly from the start date.",
        },
        {
          ref: "Leave policy 2026, section 4.2",
          before: "",
          quote: "Up to five days of unused leave may be carried over",
          after: " and must be taken before the end of March.",
        },
      ],
    },
    travel: {
      question: "Can I fly business class?",
      answer: [
        ["Only with written approval from a director", 1],
        [". Economy tickets are booked by the travel desk at least ten days before departure", 1],
        [".", 0],
      ],
      sources: [
        {
          ref: "Travel policy, Booking",
          before: "",
          quote:
            "Economy tickets are booked by the travel desk at least ten days before departure. Business class tickets need written approval from a director.",
          after: "",
        },
      ],
    },
    parental: {
      question: "How many weeks of parental leave do we get?",
      notFound: ["weeks", "parental"],
    },
  };

  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const questionEl = document.getElementById("demo-question");
  const answerEl = document.getElementById("demo-answer");
  const chips = Array.from(document.querySelectorAll(".chip"));
  let run = 0;

  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, still ? 0 : ms));
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  };
  const show = async (node, delay) => {
    answerEl.append(node);
    node.classList.add("reveal");
    await wait(delay);
    node.classList.add("is-in");
  };

  async function play(key) {
    const id = ++run;
    const example = EXAMPLES[key];
    chips.forEach((chip) => chip.setAttribute("aria-pressed", String(chip.dataset.q === key)));
    answerEl.replaceChildren();
    questionEl.textContent = "";

    // Type the question.
    questionEl.classList.add("is-typing");
    if (still) {
      questionEl.textContent = example.question;
    } else {
      for (const letter of example.question) {
        if (id !== run) return;
        questionEl.textContent += letter;
        await wait(22);
      }
    }
    questionEl.classList.remove("is-typing");
    await wait(350);
    if (id !== run) return;

    if (example.notFound) {
      const box = el("div", "notfound");
      box.append(el("h3", null, "Not found in your documents"));
      box.append(el("p", null, "Your documents never mention some of the words in this question."));
      const missing = el("p", null, "Words with no match: ");
      missing.append(el("span", "missing", example.notFound.join(", ")));
      box.append(missing);
      box.append(el("p", null, "No answer is made up. Try other words, or upload a document that covers it."));
      await show(box, 30);
      return;
    }

    const answer = el("p", "answer");
    for (const [text, cite] of example.answer) {
      answer.append(document.createTextNode(text));
      if (cite) answer.append(el("sup", null, String(cite)));
    }
    await show(answer, 30);

    for (const [index, source] of example.sources.entries()) {
      await wait(380);
      if (id !== run) return;
      const card = el("div", "source");
      const ref = el("p", "source__ref");
      ref.append(el("b", null, String(index + 1)), document.createTextNode(source.ref));
      const text = el("p", "source__text");
      text.append(document.createTextNode(source.before), el("mark", null, source.quote), document.createTextNode(source.after));
      card.append(ref, text);
      await show(card, 30);
      await wait(420);
      card.classList.add("is-lit");
    }
  }

  chips.forEach((chip) => chip.addEventListener("click", () => play(chip.dataset.q)));
  play("holiday");
})();
