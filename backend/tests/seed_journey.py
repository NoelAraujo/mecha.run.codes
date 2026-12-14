import json
from secrets import token_urlsafe
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import connection, transaction

tag = uuid4().hex[:8]
email = f"stage4-{tag}@example.invalid"
password = token_urlsafe()
teacher_email = f"stage4-teacher-{tag}@example.invalid"
teacher_password = token_urlsafe()
monitor_email = f"monitor-{tag}@example.invalid"
monitor_password = token_urlsafe()
admin_email = f"admin-{tag}@example.invalid"
admin_password = token_urlsafe()
with transaction.atomic(), connection.cursor() as cursor:

    def insert(query, args=()):
        cursor.execute(query, args)
        return cursor.fetchone()[0]

    def create_account(address, secret, name, role):
        get_user_model().objects.create_user(
            username=address, email=address, password=secret
        )
        cursor.execute(
            "INSERT INTO users(email,name,password,type,confirmed) VALUES (%s,%s,'unused',%s,true)",
            [address, name, role],
        )

    create_account(email, password, "Aluno de homologação", 0)
    create_account(teacher_email, teacher_password, "Professor de homologação", 2)
    create_account(monitor_email, monitor_password, "Monitor de homologação", 0)
    create_account(admin_email, admin_password, "Administrador de homologação", 3)
    university = insert(
        "INSERT INTO universities(abbreviation,name) VALUES (%s,'Smoke') RETURNING id",
        [tag],
    )
    course = insert(
        "INSERT INTO courses(code,title,university_id) VALUES (%s,'Smoke',%s) RETURNING id",
        [tag, university],
    )
    classroom = f"Etapa 4 {tag}"
    offering = insert(
        "INSERT INTO offerings(course_id,year,term,end_date,classroom) VALUES (%s,2026,2,current_date+1,%s) RETURNING id",
        [course, classroom],
    )
    cursor.executemany(
        "INSERT INTO enrollments(offering_id,user_email,role) VALUES (%s,%s,%s)",
        [
            (offering, email, 0),
            (offering, monitor_email, 1),
            (offering, teacher_email, 2),
        ],
    )
    exercise = insert(
        "INSERT INTO exercises(offering_id,title,description,user_email,deadline,open_date) VALUES (%s,'Dobro da entrada','Leia um inteiro e imprima o dobro.',%s,now()+interval '1 day',now()-interval '1 day') RETURNING id",
        [offering, email],
    )
    cursor.execute(
        "INSERT INTO allowed_files_exercises(exercise_id,allowed_file_id) SELECT %s,id FROM allowed_files WHERE extension='py'",
        [exercise],
    )
    assert cursor.rowcount == 1
    case = insert(
        "INSERT INTO exercise_cases(exercise_id,input_type,output_type,maxmemsize,cputime,stacksize,file_size) VALUES (%s,1,1,128,3,16,1024) RETURNING id",
        [exercise],
    )
print(
    json.dumps(
        {
            "email": email,
            "password": password,
            "classroom": classroom,
            "teacher_email": teacher_email,
            "teacher_password": teacher_password,
            "monitor_email": monitor_email,
            "monitor_password": monitor_password,
            "admin_email": admin_email,
            "admin_password": admin_password,
            "case": case,
            "exercise": exercise,
        }
    )
)
