# Life planner

A personal dashboard for school and goals. It runs on your own Windows PC and
keeps your data there, in `data/tracker.db`, which is not stored in Git.

- **Home**: GPA, savings, what to work on and your next 10 calendar events
- **Add**: one page for adding money, marks, tasks, events, courses and goals
- **Planner**: all your tasks and events, study hours, Google Calendar
- **Courses**: marks, targets, term GPA and a target grade calculator
- **Transfer**: required courses and deadlines
- **Savings**: goals, how new money is split between them, and projected finish dates

## Use it

You need Python 3.13 from python.org or the Microsoft Store.

- On your PC: double-click `start.bat`. It opens in your browser at
  http://localhost:5000. Close the small window to stop it.
- On your phone: double-click `start-phone.bat` and follow the window. Your phone
  has to be on the same Wi-Fi. Only use this on a network you trust, because the
  connection isn't encrypted.

To back up your data, close the app and copy the `data` folder somewhere safe.
It can include your private calendar link, so don't share it.

## Run the tests

    .venv\Scripts\python.exe -m unittest
