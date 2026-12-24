# Azure GenAIOps Agents

Two AI agents on Microsoft Foundry, with the operations work around them: prompt versions, automated evaluation, CI/CD, tracing, and cost comparison.

| Agent | What it does |
|---|---|
| **Trail Guide** | Gives hiking and camping advice for a fictional outdoor store, Adventure Works |
| **Fitness Trainer** | Coaches strength, jump, and MMA conditioning in a Streamlit app for Mac and iPhone |

This repo builds on Microsoft's [mslearn-genaiops](https://github.com/MicrosoftLearning/mslearn-genaiops) labs. The trail guide, evaluation script, monitoring scripts, and infrastructure started there.

**What I added:** the fitness trainer, the `gpt-4.1-mini` setup, test runs, comparisons, and the [evaluation analysis](experiments/automated/evaluation_analysis.md).

## Main results

### 1. The AI judge missed real errors

I scored 89 saved trail guide answers with `gpt-4.1-mini` as the judge, on a 1 to 5 scale.

| Evaluator | Run 1 | Run 2 | Pass rate |
|---|---|---|---|
| Intent Resolution | 5.00 | 5.00 | 100% |
| Relevance | 5.00 | 5.00 | 100% |
| Groundedness | 4.97 | 4.98 | 100% |

The scores were repeatable: 266 of 267 matched between the two runs. But a manual review found errors in answers that scored 5 on everything:

- **Hiking time:** The fitness adjustment was backward.
- **Water treatment:** It said iodine kills all pathogens. It does not reliably kill Cryptosporidium.
- **Getting lost:** It suggested following a drainage downhill without saying that this is a dangerous last resort.

**Lesson:** Groundedness compares an answer with a reference text. It does not check whether the answer is true. Safety answers still need a person to review them.

### 2. A shorter prompt did not make the agent faster

Average per question, from 2 runs of 5 test questions:

| Prompt | Prompt tokens | Answer tokens | Total tokens | Time |
|---|---|---|---|---|
| V1 | 69 | 151 | 220 | 1.48s |
| V2 | 111 | 400 | 511 | 3.09s |
| V3 | 167 | 383 | 550 | 2.78s |
| V4 (concise) | 89 | 405 | 494 | 2.78s |

V4 cut the prompt by 47% compared with V3, but its answers were about 6% longer. Total tokens fell by only 10%, and the time did not change.

**Lesson:** To lower cost and delay, limit the length of the answer, not only the prompt.

### 3. Small manual review: baseline and concise prompts

Average scores on the same 5 questions:

| Prompt | Intent Resolution | Relevance | Groundedness |
|---|---|---|---|
| Baseline | 4.4 | 4.4 | 3.4 |
| Concise | 4.2 | 4.8 | 4.6 |

The baseline invented a trail and product names. The concise prompt did better on Groundedness, but 5 questions are too few to prove a difference. See [baseline](experiments/baseline/evaluation.csv) and [concise](experiments/optimized-concise/evaluation.csv).

## How it works

```mermaid
flowchart LR
    A[Change a prompt] --> B[Open a pull request]
    B --> C[GitHub Actions]
    C -->|OIDC sign-in, no password| D[Microsoft Foundry]
    D --> E[Score 89 saved answers]
    E --> F[Post scores on the PR]
    G[Monitoring script] --> D
    G --> H[Application Insights traces]
```

## Project structure

| Path | Contents |
|---|---|
| `src/agents/trail_guide_agent/` | Trail guide agent and its prompt versions |
| `src/agents/fitness_trainer/` | Fitness trainer agent and Streamlit app |
| `src/evaluators/evaluate_agent.py` | Cloud evaluation script |
| `src/tests/` | Monitoring, trace viewer, and test prompts |
| `data/` | 89 question and answer pairs |
| `experiments/` | Results and analysis |
| `infra/` | Azure infrastructure in Bicep |
| `.github/workflows/` | Evaluation workflow for pull requests |
| `docs/` | Microsoft's original lab guides |

## Run it on a Mac

You need Python 3.11 or later, the Azure CLI, the Azure Developer CLI, and an Azure subscription with quota for the model in `infra/main.bicep`. Azure resources and model calls can cost money.

**1. Install**

```bash
git clone https://github.com/mingislight/azure-genaiops-agents
cd azure-genaiops-agents
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

**2. Create the Azure resources**

```bash
az login
azd auth login
azd up
azd env get-values > .env
```

**3. Add these lines to `.env`**

```dotenv
AGENT_NAME="trail-guide"
MODEL_NAME="gpt-4.1-mini"
```

`MODEL_NAME` must match your deployment name exactly. Never commit `.env`.

**4. Create the trail guide, then evaluate and monitor**

```bash
python src/agents/trail_guide_agent/trail_guide_agent.py
python src/evaluators/evaluate_agent.py
python src/tests/run_monitoring.py
python src/tests/check_traces.py
```

An evaluation takes about 10 minutes. Traces can take a few minutes to appear.

**5. Remove the Azure resources when you finish**

```bash
azd down
```

This deletes the whole project, including its agents and evaluation results.

## Fitness trainer

The trainer has four programs: jump training, 5/3/1 Boring But Big, CrossFit, and Strongman. **Code picks the session and does the math. The model only explains and coaches.** This keeps the model from inventing weights or sets.

```bash
python -m pip install streamlit
bash src/agents/fitness_trainer/start.sh
```

- The jump program needs one `.xlsx` workbook in `src/agents/fitness_trainer/`. The workbook is not included.
- To open the app on an iPhone, add `TRAINER_PIN` to `.env` and use the same Wi-Fi.
- Training logs and workbooks stay on your computer. Git ignores them.

The trainer gives general coaching, not medical advice.

## Automated evaluation on GitHub

The workflow runs when a pull request changes a file in `src/agents/trail_guide_agent/`. You can also start it by hand from the **Actions** tab.

| Type | Names |
|---|---|
| Secrets | `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, `AZURE_AI_PROJECT_ENDPOINT` |
| Variable | `MODEL_NAME` |

## Choosing a fine-tuning method

Notes from the simulated fine-tuning lab. I have not trained a model for this project.

| Problem | Method | Training data |
|---|---|---|
| Wrong format or style | SFT | Question and one ideal answer |
| Wrong tone or preference | DPO | Question with a better and a worse answer |
| Many right answers that can be scored | RFT | Question and a grader |

## Known limits

- The evaluation scores saved answers, so a prompt change does not change the scores.
- The workflow reports scores but does not block a pull request with low scores.
- Almost every score is 5, so the test cannot show small improvements.
- The speed and token tests use only 5 questions.

## Next steps

1. Correct the three flawed answers and the water treatment reference answer.
2. Add wrong and unsafe answers to test the judge.
3. Generate new answers from the live agent before each evaluation.
4. Add an answer length limit to V4 and measure it again.

## License

MIT. See [LICENSE](LICENSE).
