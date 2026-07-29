# Task allocation
## Requirements
 - A task should be assignable to one agent which can be a robot, human 1, human 2
 - The order of the task is only based on dependency additional adjustments are not possible
 - Three different terminals where the human can see the assigned tasks and also about the completion confirmation and one for the robot to see what is executed
 - Detail login about all the different action which are performed and any disruptions

## Building
 - At the storage only one time can be stored and not multiple because for the getting it the order is not defined

## Question
 - In the storage should all parts be available or only the parts the robot needs
   - If all parts it can be easy be programmed but lot of pices are needed
   - If only necessary parts then logic or specific setup needs to be available based on the task
   - -> it would be possible to export based on the final Json all the parts relevant for the robot and then create a list how it needs to be setup
 - Exception handling if there is a colision how to react in program and check how to continue
 - 
## Decision

## Start
In order to start the execution it is important to have first the terminals running and then start the main program:
 1. ``python .\human_ui.py HUMAN1 6001`` 
 2. ``python .\human_ui.py HUMAN2 6002`` 
 3. ``python .\robot_log_ui.py``
 4. ``python .\program.py``

The configuration needs to be performed in ``dackel_tasks.json``.

Start of the backend:
1. ``.\venv\Scripts\Activate.ps``
2. ``uvicorn main:app --reload``