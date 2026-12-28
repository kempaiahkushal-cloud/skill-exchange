"""Deterministic synthetic student population – used for seeding the demo DB and for evaluating the matcher."""
import random
from .matching import Profile

CLUSTERS = {
    "ml": {"skills": ["Machine Learning", "Deep Learning", "Data Science", "Statistics", "Python", "NumPy", "Neural Networks"],
           "bio": ["I love building machine learning models and exploring datasets.", "Into AI research, data analysis and predictive modelling.",
                   "Kaggle enthusiast who enjoys training neural networks."],
           "goal": ["I want to build neural networks and AI models", "get started with data analysis and predictive models",
                    "learn how to train models on real datasets"]},
    "web": {"skills": ["React", "JavaScript", "CSS", "HTML", "Node.js", "TypeScript", "UI Design"],
            "bio": ["Frontend developer who enjoys crafting responsive web interfaces.", "Full stack web builder, loves clean UI and APIs.",
                    "I build websites and web apps with modern JavaScript."],
            "goal": ["I want to build modern websites and web apps", "learn how to design responsive user interfaces",
                     "become a full stack web developer"]},
    "core": {"skills": ["Data Structures", "Algorithms", "C++", "Java", "Competitive Programming", "System Design"],
             "bio": ["Placement mentor focused on problem solving and algorithms.", "I enjoy competitive programming and core CS fundamentals.",
                     "Strong in coding interviews, complexity analysis and design."],
             "goal": ["prepare for coding interviews and placements", "get better at problem solving and complexity",
                      "understand core computer science fundamentals"]},
    "embedded": {"skills": ["Arduino", "Embedded C", "IoT", "Circuit Design", "MATLAB"],
                 "bio": ["Electronics hobbyist building sensors and microcontroller projects.", "I work with embedded boards, circuits and IoT prototypes.",
                         "Hardware tinkerer who loves signal processing simulations."],
                 "goal": ["build hardware projects with microcontrollers and sensors", "learn how to prototype connected devices",
                          "get hands-on with circuits and electronics"]},
    "business": {"skills": ["Public Speaking", "Resume Writing", "Excel", "Product Management", "Digital Marketing"],
                 "bio": ["I coach students on presentations and career readiness.", "Marketing and product enthusiast who loves spreadsheets.",
                         "Helps peers craft resumes and ace interviews."],
                 "goal": ["improve my presentation and communication skills", "learn how to plan and market a product",
                          "get better at resumes and career planning"]},
}
FIRST = "Aarav Diya Rohan Meera Karan Ananya Vikram Isha Arjun Sneha Rahul Priya Nikhil Kavya Siddharth Tanvi Aditya Pooja Varun Riya Harsh Neha Manav Shreya Yash Aditi Dev Nisha Ishaan Sanya".split()
LAST = "Sharma Rao Nair Iyer Gupta Menon Reddy Patel Kulkarni Joshi Bhat Shetty Verma Singh Das Pillai Hegde Naik Kapoor Mehta".split()
UNIS = ["PES University", "RV College", "BMS College", "Christ University", "MS Ramaiah", "Dayananda Sagar"]
AVAIL = ["weekday evenings", "weekends", "weekday mornings", "weekend afternoons", "evenings and weekends", "weekday afternoons", ""]


def generate(n=60, seed=7):
    """Returns (profiles, truth) where truth[student_id] = set(ids of mentors relevant to the student's goal)."""
    rng = random.Random(seed)
    keys = list(CLUSTERS)
    profiles, goal_of = [], {}
    for i in range(1, n + 1):
        home = rng.choice(keys)
        pool = CLUSTERS[home]["skills"]
        teach = rng.sample(pool, rng.randint(2, 3))
        if rng.random() < 0.2:  # some mentors cross over into a second domain
            teach.append(rng.choice(CLUSTERS[rng.choice(keys)]["skills"]))
        goal = rng.choice([k for k in keys if k != home] if rng.random() < .7 else keys)
        learn = rng.sample(CLUSTERS[goal]["skills"], 1) if rng.random() < .45 else []  # often only free text
        profiles.append(Profile(
            id=i, name=f"{rng.choice(FIRST)} {rng.choice(LAST)}", teach=list(dict.fromkeys(teach)), learn=learn,
            interests=rng.choice(CLUSTERS[goal]["goal"]), bio=rng.choice(CLUSTERS[home]["bio"]),
            availability=rng.choice(AVAIL), university=rng.choice(UNIS),
            n_reviews=(k := rng.choice([0, 0, 2, 5, 9])), avg_rating=round(rng.uniform(3.6, 5.0), 2) if k else None,
            taught=k + rng.randint(0, 3)))
        goal_of[i] = goal
    truth = {}
    for p in profiles:
        cl = set(CLUSTERS[goal_of[p.id]]["skills"])
        truth[p.id] = {q.id for q in profiles if q.id != p.id and cl & set(q.teach)}
    return profiles, truth
