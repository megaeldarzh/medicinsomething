import csv
import os
import re
import tempfile
import uuid
from datetime import date, datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk


APP_TITLE = "Rock & Metal • Запись к врачу"
DATE_FORMAT = "%d.%m.%Y"
MAX_COMPLAINTS = 300
CSV_PATH = Path(__file__).with_name("appointments.csv")

DOCTORS = {
    "Терапевт": ["Джеймс Хэтфилд", "Брюс Дикинсон"],
    "Кардиолог": ["Оззи Осборн", "Ронни Джеймс Дио"],
    "Невролог": ["Дэйв Мастейн", "Лемми Килмистер"],
    "Офтальмолог": ["Слэш", "Томми Ли"],
    "Стоматолог": ["Элис Купер", "Стиви Тайлер"],
}
LEGACY_DOCTOR_NAMES = {
    "Иванова Анна Сергеевна": "Джеймс Хэтфилд",
    "Петров Алексей Николаевич": "Брюс Дикинсон",
    "Смирнова Елена Викторовна": "Оззи Осборн",
    "Ким Дмитрий Олегович": "Ронни Джеймс Дио",
    "Кузнецова Мария Игоревна": "Дэйв Мастейн",
    "Соколов Павел Андреевич": "Лемми Килмистер",
    "Попова Ольга Владимировна": "Слэш",
    "Морозов Илья Сергеевич": "Томми Ли",
    "Васильева Наталья Петровна": "Элис Купер",
    "Орлов Максим Евгеньевич": "Стиви Тайлер",
}
TIMES = [f"{hour:02d}:{minute:02d}" for hour in range(9, 17) for minute in (0, 30)]
STATUSES = ["Запланирован", "Пациент принят", "Отменён", "Пациент не явился"]
CSV_FIELDS = [
    "id",
    "patient",
    "iin",
    "birth_date",
    "phone",
    "email",
    "specialty",
    "doctor",
    "appointment_date",
    "time",
    "visit_type",
    "format",
    "complaints",
    "status",
]


class AppointmentApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1180x760")
        self.root.minsize(850, 600)
        self.records = []
        self.editing_id = None

        self._create_variables()
        self._create_widgets()
        self._load_records()
        self._refresh_table()

    def _create_variables(self):
        self.patient_var = tk.StringVar()
        self.iin_var = tk.StringVar()
        self.birth_var = tk.StringVar()
        self.age_var = tk.StringVar(value="Возраст: —")
        self.phone_var = tk.StringVar()
        self.email_var = tk.StringVar()
        self.specialty_var = tk.StringVar()
        self.doctor_var = tk.StringVar()
        self.appointment_date_var = tk.StringVar()
        self.time_var = tk.StringVar()
        self.visit_type_var = tk.StringVar(value="Первичный")
        self.format_var = tk.StringVar(value="Очный")
        self.complaint_count_var = tk.StringVar(value=f"0 / {MAX_COMPLAINTS}")
        self.status_var = tk.StringVar(value=STATUSES[0])

        self.search_patient_var = tk.StringVar()
        self.search_iin_var = tk.StringVar()
        self.filter_doctor_var = tk.StringVar()
        self.filter_date_var = tk.StringVar()
        self.filter_status_var = tk.StringVar()

    def _create_widgets(self):
        self._configure_style()
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        form = ttk.LabelFrame(self.root, text="Данные пациента и параметры приёма", padding=10)
        form.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)
        form.columnconfigure(5, weight=1)

        self.patient_entry = self._entry(form, "Фамилия, имя, отчество:", self.patient_var, 0, 0, 1)
        self._entry(form, "ИИН (12 цифр):", self.iin_var, 0, 2, 3)
        self.birth_entry = self._entry(form, "Дата рождения (ДД.ММ.ГГГГ):", self.birth_var, 1, 0, 1)
        self.birth_entry.bind("<KeyRelease>", self._update_age_display)
        self.birth_entry.bind("<FocusOut>", self._update_age_display)
        ttk.Label(form, textvariable=self.age_var).grid(row=1, column=2, sticky="w", padx=6, pady=4)
        self._entry(form, "Телефон:", self.phone_var, 1, 3, 4)
        self._entry(form, "Электронная почта:", self.email_var, 2, 0, 1)

        ttk.Label(form, text="Специальность:").grid(row=2, column=2, sticky="w", padx=6, pady=4)
        self.specialty_box = ttk.Combobox(
            form,
            textvariable=self.specialty_var,
            values=list(DOCTORS),
            state="readonly",
        )
        self.specialty_box.grid(row=2, column=3, sticky="ew", padx=6, pady=4)
        self.specialty_box.bind("<<ComboboxSelected>>", self._update_doctors)

        ttk.Label(form, text="Врач:").grid(row=2, column=4, sticky="w", padx=6, pady=4)
        self.doctor_box = ttk.Combobox(form, textvariable=self.doctor_var, state="readonly")
        self.doctor_box.grid(row=2, column=5, sticky="ew", padx=6, pady=4)

        self._entry(form, "Дата приёма (ДД.ММ.ГГГГ):", self.appointment_date_var, 3, 0, 1)
        ttk.Label(form, text="Время:").grid(row=3, column=2, sticky="w", padx=6, pady=4)
        ttk.Combobox(form, textvariable=self.time_var, values=TIMES, state="readonly").grid(
            row=3, column=3, sticky="ew", padx=6, pady=4
        )

        type_frame = ttk.Frame(form)
        type_frame.grid(row=3, column=4, columnspan=2, sticky="w", padx=6, pady=4)
        ttk.Label(type_frame, text="Тип:").pack(side="left", padx=(0, 5))
        for value in ("Первичный", "Повторный"):
            ttk.Radiobutton(type_frame, text=value, variable=self.visit_type_var, value=value).pack(
                side="left", padx=3
            )

        format_frame = ttk.Frame(form)
        format_frame.grid(row=4, column=0, columnspan=3, sticky="w", padx=6, pady=4)
        ttk.Label(format_frame, text="Формат:").pack(side="left", padx=(0, 5))
        for value in ("Очный", "Онлайн"):
            ttk.Radiobutton(format_frame, text=value, variable=self.format_var, value=value).pack(
                side="left", padx=3
            )

        ttk.Label(form, text="Жалобы (до 300 символов):").grid(
            row=4, column=3, columnspan=2, sticky="w", padx=6, pady=(7, 0)
        )
        self.complaints = tk.Text(
            form,
            height=3,
            wrap="word",
            undo=True,
            relief="flat",
            borderwidth=1,
            padx=8,
            pady=7,
            background="#18181b",
            foreground="#f4f4f5",
            insertbackground="#dc2626",
            selectbackground="#7f1d1d",
            selectforeground="#ffffff",
        )
        self.complaints.grid(row=5, column=0, columnspan=5, sticky="ew", padx=6, pady=4)
        self.complaints.bind("<KeyPress>", self._limit_complaints)
        self.complaints.bind("<<Paste>>", self._limit_complaints)
        self.complaints.bind("<KeyRelease>", self._update_complaint_count)
        ttk.Label(form, textvariable=self.complaint_count_var).grid(
            row=5, column=5, sticky="ne", padx=6, pady=4
        )

        actions = ttk.Frame(form)
        actions.grid(row=6, column=0, columnspan=6, sticky="ew", padx=4, pady=(6, 0))
        buttons = [
            ("Записаться на приём", self.add_appointment),
            ("Изменить выбранную", self.load_selected_for_edit),
            ("Сохранить изменения", self.update_appointment),
            ("Изменить статус", self.change_status),
            ("Отменить запись", self.cancel_appointment),
            ("Удалить", self.delete_appointment),
            ("Подробности", self.show_details),
            ("Очистить форму", self.clear_form),
        ]
        for text, command in buttons:
            style = "Secondary.TButton"
            if text == "Записаться на приём":
                style = "Primary.TButton"
            elif text in ("Удалить", "Отменить запись"):
                style = "Danger.TButton"
            ttk.Button(actions, text=text, command=command, style=style).pack(
                side="left", padx=3, pady=2
            )

        listing = ttk.LabelFrame(self.root, text="Записи на приём", padding=8)
        listing.grid(row=1, column=0, sticky="nsew", padx=10, pady=(4, 10))
        listing.columnconfigure(0, weight=1)
        listing.rowconfigure(1, weight=1)
        self._create_filters(listing)

        columns = ("patient", "doctor", "specialty", "date", "time", "format", "status")
        self.tree = ttk.Treeview(listing, columns=columns, show="headings", selectmode="browse")
        headings = {
            "patient": ("Пациент", 180),
            "doctor": ("Врач", 190),
            "specialty": ("Специальность", 120),
            "date": ("Дата", 95),
            "time": ("Время", 75),
            "format": ("Формат", 85),
            "status": ("Статус", 145),
        }
        for column, (title, width) in headings.items():
            self.tree.heading(column, text=title)
            self.tree.column(column, width=width, minwidth=65, stretch=True, anchor="w")
        self.tree.tag_configure("Запланирован", background="#3f1518", foreground="#fafafa")
        self.tree.tag_configure("Пациент принят", background="#4a1d23", foreground="#fafafa")
        self.tree.tag_configure("Отменён", background="#27272a", foreground="#a1a1aa")
        self.tree.tag_configure("Пациент не явился", background="#581c1c", foreground="#fafafa")

        vertical = ttk.Scrollbar(listing, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(listing, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=1, column=0, sticky="nsew")
        vertical.grid(row=1, column=1, sticky="ns")
        horizontal.grid(row=2, column=0, sticky="ew")
        self.tree.bind("<Double-1>", lambda _event: self.show_details())

    def _configure_style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        background = "#111113"
        panel = "#18181b"
        text = "#f4f4f5"
        muted = "#a1a1aa"
        border = "#3f3f46"
        accent = "#991b1b"
        accent_hover = "#b91c1c"

        self.root.configure(background=background)
        style.configure(".", font=("Segoe UI", 10), foreground=text)
        style.configure("TFrame", background=background)
        style.configure("TLabelframe", background=panel, bordercolor=border, lightcolor=border, darkcolor=border)
        style.configure(
            "TLabelframe.Label",
            background=panel,
            foreground=text,
            font=("Segoe UI Semibold", 10),
        )
        style.configure("TLabel", background=panel, foreground=text)
        style.configure("TRadiobutton", background=panel, foreground=text)
        style.map("TRadiobutton", foreground=[("disabled", muted)])
        style.configure("TEntry", fieldbackground="#18181b", foreground=text, bordercolor=border, insertcolor=text, padding=5)
        style.configure("TCombobox", fieldbackground="#18181b", foreground=text, bordercolor=border, padding=5)
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", "#18181b")],
            foreground=[("readonly", text)],
            selectbackground=[("readonly", accent)],
            selectforeground=[("readonly", "#ffffff")],
        )
        style.configure(
            "Treeview",
            background="#18181b",
            fieldbackground="#18181b",
            foreground=text,
            rowheight=30,
            bordercolor=border,
        )
        style.configure(
            "Treeview.Heading",
            background="#2a0a0d",
            foreground=text,
            relief="flat",
            font=("Segoe UI Semibold", 10),
            padding=(8, 6),
        )
        style.map("Treeview.Heading", background=[("active", "#450a0a")])
        style.configure("TButton", padding=(10, 7), borderwidth=0, foreground=text)
        style.configure(
            "Primary.TButton",
            background=accent,
            foreground="#ffffff",
            font=("Segoe UI Semibold", 10),
            padding=(12, 7),
        )
        style.map("Primary.TButton", background=[("active", accent_hover), ("pressed", "#7f1d1d")])
        style.configure("Secondary.TButton", background="#27272a", foreground=text, padding=(10, 7))
        style.map("Secondary.TButton", background=[("active", "#3f3f46"), ("pressed", "#52525b")])
        style.configure("Danger.TButton", background="#450a0a", foreground="#fecaca", padding=(10, 7))
        style.map("Danger.TButton", background=[("active", "#7f1d1d"), ("pressed", "#991b1b")])
        style.configure("TScrollbar", background="#3f3f46", troughcolor=background)

    @staticmethod
    def _entry(parent, label, variable, row, label_column, entry_column):
        ttk.Label(parent, text=label).grid(row=row, column=label_column, sticky="w", padx=6, pady=4)
        entry = ttk.Entry(parent, textvariable=variable)
        entry.grid(row=row, column=entry_column, sticky="ew", padx=6, pady=4)
        return entry

    def _create_filters(self, parent):
        filters = ttk.Frame(parent)
        filters.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 7))
        ttk.Label(filters, text="Ф. И. О.:").pack(side="left", padx=(0, 4))
        patient_search = ttk.Entry(filters, textvariable=self.search_patient_var, width=19)
        patient_search.pack(side="left", padx=(0, 8))
        patient_search.bind("<KeyRelease>", lambda _event: self._refresh_table())
        ttk.Label(filters, text="ИИН:").pack(side="left", padx=(0, 4))
        iin_search = ttk.Entry(filters, textvariable=self.search_iin_var, width=14)
        iin_search.pack(side="left", padx=(0, 8))
        iin_search.bind("<KeyRelease>", lambda _event: self._refresh_table())

        ttk.Label(filters, text="Врач:").pack(side="left", padx=(0, 4))
        doctor_filter = ttk.Combobox(
            filters,
            textvariable=self.filter_doctor_var,
            values=[""] + [doctor for doctors in DOCTORS.values() for doctor in doctors],
            state="readonly",
            width=22,
        )
        doctor_filter.pack(side="left", padx=(0, 8))
        doctor_filter.bind("<<ComboboxSelected>>", lambda _event: self._refresh_table())
        ttk.Label(filters, text="Дата:").pack(side="left", padx=(0, 4))
        date_filter = ttk.Entry(filters, textvariable=self.filter_date_var, width=12)
        date_filter.pack(side="left", padx=(0, 8))
        date_filter.bind("<KeyRelease>", lambda _event: self._refresh_table())
        ttk.Label(filters, text="Статус:").pack(side="left", padx=(0, 4))
        status_filter = ttk.Combobox(
            filters,
            textvariable=self.filter_status_var,
            values=[""] + STATUSES,
            state="readonly",
            width=18,
        )
        status_filter.pack(side="left", padx=(0, 8))
        status_filter.bind("<<ComboboxSelected>>", lambda _event: self._refresh_table())
        ttk.Button(filters, text="Показать все", command=self.clear_filters).pack(side="left")

    def _limit_complaints(self, event):
        if event.keysym in ("BackSpace", "Delete", "Left", "Right", "Home", "End", "Tab"):
            self.root.after_idle(self._update_complaint_count)
            return
        if event.state & 0x4:
            self.root.after_idle(self._update_complaint_count)
            return
        if len(self.complaints.get("1.0", "end-1c")) >= MAX_COMPLAINTS:
            return "break"
        self.root.after_idle(self._update_complaint_count)

    def _update_complaint_count(self, _event=None):
        value = self.complaints.get("1.0", "end-1c")
        if len(value) > MAX_COMPLAINTS:
            self.complaints.delete(f"1.0+{MAX_COMPLAINTS}c", "end")
            value = self.complaints.get("1.0", "end-1c")
        self.complaint_count_var.set(f"{len(value)} / {MAX_COMPLAINTS}")

    def _update_doctors(self, _event=None):
        doctors = DOCTORS.get(self.specialty_var.get(), [])
        self.doctor_box.configure(values=doctors)
        self.doctor_var.set("")

    def _update_age_display(self, _event=None):
        try:
            birth_date = self._parse_date(self.birth_var.get(), "рождения")
            if birth_date > date.today():
                raise ValueError("Дата рождения не может быть в будущем.")
            self.age_var.set(f"Возраст: {self._age(birth_date)}")
        except ValueError:
            self.age_var.set("Возраст: —")

    @staticmethod
    def _parse_date(value, label):
        try:
            parsed = datetime.strptime(value.strip(), DATE_FORMAT).date()
        except ValueError:
            raise ValueError(f"Введите корректную дату «{label}» в формате ДД.ММ.ГГГГ.")
        if parsed.strftime(DATE_FORMAT) != value.strip():
            raise ValueError(f"Введите дату «{label}» в формате ДД.ММ.ГГГГ.")
        return parsed

    @staticmethod
    def _age(birth_date):
        today = date.today()
        return today.year - birth_date.year - (
            (today.month, today.day) < (birth_date.month, birth_date.day)
        )

    def _validate_form(self):
        patient = self.patient_var.get().strip()
        if not patient:
            raise ValueError("Заполните Ф. И. О. пациента.")

        iin = self.iin_var.get().strip()
        if not re.fullmatch(r"\d{12}", iin):
            raise ValueError("ИИН должен содержать ровно 12 цифр.")

        birth_date = self._parse_date(self.birth_var.get(), "даты рождения")
        age = self._age(birth_date)
        if birth_date > date.today() or age > 120:
            raise ValueError("Проверьте дату рождения: возраст должен быть от 0 до 120 лет.")

        phone = self.phone_var.get().strip()
        if not re.fullmatch(r"[+0-9()\-\s]+", phone) or not 7 <= sum(c.isdigit() for c in phone) <= 15:
            raise ValueError("Телефон может содержать цифры, пробелы, «+», «-» и скобки; требуется 7–15 цифр.")

        email = self.email_var.get().strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Введите корректный адрес электронной почты с символами @ и точкой.")

        specialty = self.specialty_var.get()
        doctor = self.doctor_var.get()
        if specialty not in DOCTORS or doctor not in DOCTORS.get(specialty, []):
            raise ValueError("Выберите специальность и врача.")

        appointment_date = self._parse_date(self.appointment_date_var.get(), "приёма")
        if appointment_date < date.today():
            raise ValueError("Нельзя записаться на прошедшую дату.")

        appointment_time = self.time_var.get()
        if appointment_time not in TIMES:
            raise ValueError("Выберите доступное время приёма.")

        complaints = self.complaints.get("1.0", "end-1c").strip()
        if len(complaints) > MAX_COMPLAINTS:
            raise ValueError(f"Описание жалоб не должно превышать {MAX_COMPLAINTS} символов.")

        return {
            "patient": patient,
            "iin": iin,
            "birth_date": birth_date.strftime(DATE_FORMAT),
            "phone": phone,
            "email": email,
            "specialty": specialty,
            "doctor": doctor,
            "appointment_date": appointment_date.strftime(DATE_FORMAT),
            "time": appointment_time,
            "visit_type": self.visit_type_var.get(),
            "format": self.format_var.get(),
            "complaints": complaints,
        }

    def _has_conflict(self, data, exclude_id=None):
        return any(
            record["id"] != exclude_id
            and record["doctor"] == data["doctor"]
            and record["appointment_date"] == data["appointment_date"]
            and record["time"] == data["time"]
            and record["status"] != "Отменён"
            for record in self.records
        )

    def add_appointment(self):
        try:
            data = self._validate_form()
            if self._has_conflict(data):
                messagebox.showwarning(
                    "Время занято",
                    "Это время у выбранного врача уже занято. Пожалуйста, выберите другое свободное время.",
                    parent=self.root,
                )
                return
            data["id"] = str(uuid.uuid4())
            data["status"] = STATUSES[0]
            self.records.append(data)
            if not self._save_records():
                self.records.pop()
                return
            self._refresh_table()
            self.clear_form()
            messagebox.showinfo("Успешно", "Запись на приём зарегистрирована.", parent=self.root)
        except ValueError as error:
            messagebox.showerror("Ошибка ввода", str(error), parent=self.root)

    def _selected_record(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showerror("Не выбрана запись", "Сначала выберите запись в таблице.", parent=self.root)
            return None
        record_id = selection[0]
        return next((record for record in self.records if record["id"] == record_id), None)

    def load_selected_for_edit(self):
        record = self._selected_record()
        if record is None:
            return
        self.editing_id = record["id"]
        self.patient_var.set(record["patient"])
        self.iin_var.set(record["iin"])
        self.birth_var.set(record["birth_date"])
        self.age_var.set(f"Возраст: {self._age(self._parse_date(record['birth_date'], 'рождения'))}")
        self.phone_var.set(record["phone"])
        self.email_var.set(record["email"])
        self.specialty_var.set(record["specialty"])
        self.doctor_box.configure(values=DOCTORS[record["specialty"]])
        self.doctor_var.set(record["doctor"])
        self.appointment_date_var.set(record["appointment_date"])
        self.time_var.set(record["time"])
        self.visit_type_var.set(record["visit_type"])
        self.format_var.set(record["format"])
        self.complaints.delete("1.0", tk.END)
        self.complaints.insert("1.0", record["complaints"])
        self._update_complaint_count()
        self.patient_entry.focus_set()

    def update_appointment(self):
        if self.editing_id is None:
            messagebox.showerror(
                "Нет записи для изменения",
                "Выберите запись и нажмите «Изменить выбранную».",
                parent=self.root,
            )
            return
        try:
            data = self._validate_form()
            if self._has_conflict(data, exclude_id=self.editing_id):
                messagebox.showwarning(
                    "Время занято",
                    "Это время у выбранного врача уже занято. Пожалуйста, выберите другое свободное время.",
                    parent=self.root,
                )
                return
            index = next(
                (i for i, record in enumerate(self.records) if record["id"] == self.editing_id),
                None,
            )
            if index is None:
                raise ValueError("Изменяемая запись больше не найдена.")
            previous = self.records[index]
            self.records[index] = {**data, "id": previous["id"], "status": previous["status"]}
            if not self._save_records():
                self.records[index] = previous
                return
            self._refresh_table()
            self.clear_form()
            messagebox.showinfo("Успешно", "Изменения записи сохранены.", parent=self.root)
        except ValueError as error:
            messagebox.showerror("Ошибка ввода", str(error), parent=self.root)

    def cancel_appointment(self):
        self._set_selected_status("Отменён")

    def change_status(self):
        record = self._selected_record()
        if record is None:
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Изменение статуса")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        value = tk.StringVar(value=record["status"])
        ttk.Label(dialog, text="Выберите новый статус:").pack(padx=16, pady=(14, 6))
        ttk.Combobox(dialog, textvariable=value, values=STATUSES, state="readonly").pack(
            padx=16, pady=6, fill="x"
        )

        def save_status():
            self._set_selected_status(value.get())
            dialog.destroy()

        buttons = ttk.Frame(dialog)
        buttons.pack(padx=12, pady=12)
        ttk.Button(buttons, text="Сохранить", command=save_status).pack(side="left", padx=4)
        ttk.Button(buttons, text="Отмена", command=dialog.destroy).pack(side="left", padx=4)

    def _set_selected_status(self, status):
        record = self._selected_record()
        if record is None:
            return
        previous = record["status"]
        record["status"] = status
        if not self._save_records():
            record["status"] = previous
            return
        self._refresh_table()

    def delete_appointment(self):
        record = self._selected_record()
        if record is None:
            return
        if not messagebox.askyesno(
            "Подтверждение удаления",
            f"Удалить запись пациента «{record['patient']}»?",
            parent=self.root,
        ):
            return
        index = self.records.index(record)
        removed = self.records.pop(index)
        if not self._save_records():
            self.records.insert(index, removed)
            return
        self._refresh_table()
        self.clear_form()

    def show_details(self):
        record = self._selected_record()
        if record is None:
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Подробности записи")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        details = [
            ("Пациент", record["patient"]),
            ("ИИН", record["iin"]),
            ("Дата рождения", record["birth_date"]),
            ("Возраст", str(self._age(self._parse_date(record["birth_date"], "рождения")))),
            ("Телефон", record["phone"]),
            ("Электронная почта", record["email"]),
            ("Специальность", record["specialty"]),
            ("Врач", record["doctor"]),
            ("Дата и время", f"{record['appointment_date']} {record['time']}"),
            ("Тип приёма", record["visit_type"]),
            ("Формат", record["format"]),
            ("Статус", record["status"]),
            ("Жалобы", record["complaints"] or "Не указаны"),
        ]
        body = ttk.Frame(dialog, padding=14)
        body.pack(fill="both", expand=True)
        for row, (label, value) in enumerate(details):
            ttk.Label(body, text=f"{label}:").grid(row=row, column=0, sticky="nw", padx=(0, 10), pady=3)
            ttk.Label(body, text=value, wraplength=420, justify="left").grid(
                row=row, column=1, sticky="nw", pady=3
            )
        ttk.Button(body, text="Закрыть", command=dialog.destroy).grid(
            row=len(details), column=0, columnspan=2, pady=(10, 0)
        )

    def clear_form(self):
        self.editing_id = None
        for variable in (
            self.patient_var,
            self.iin_var,
            self.birth_var,
            self.phone_var,
            self.email_var,
            self.specialty_var,
            self.doctor_var,
            self.appointment_date_var,
            self.time_var,
        ):
            variable.set("")
        self.age_var.set("Возраст: —")
        self.visit_type_var.set("Первичный")
        self.format_var.set("Очный")
        self.complaints.delete("1.0", tk.END)
        self._update_complaint_count()
        self.doctor_box.configure(values=[])

    def clear_filters(self):
        self.search_patient_var.set("")
        self.search_iin_var.set("")
        self.filter_doctor_var.set("")
        self.filter_date_var.set("")
        self.filter_status_var.set("")
        self._refresh_table()

    def _refresh_table(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        patient_query = self.search_patient_var.get().strip().casefold()
        iin_query = self.search_iin_var.get().strip()
        doctor_query = self.filter_doctor_var.get()
        date_query = self.filter_date_var.get().strip()
        status_query = self.filter_status_var.get()

        for record in self.records:
            if patient_query and patient_query not in record["patient"].casefold():
                continue
            if iin_query and iin_query not in record["iin"]:
                continue
            if doctor_query and doctor_query != record["doctor"]:
                continue
            if date_query and date_query not in record["appointment_date"]:
                continue
            if status_query and status_query != record["status"]:
                continue
            self.tree.insert(
                "",
                "end",
                iid=record["id"],
                values=(
                    record["patient"],
                    record["doctor"],
                    record["specialty"],
                    record["appointment_date"],
                    record["time"],
                    record["format"],
                    record["status"],
                ),
                tags=(record["status"],),
            )

    def _save_records(self):
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                newline="",
                encoding="utf-8-sig",
                dir=CSV_PATH.parent,
                prefix=f"{CSV_PATH.name}.",
                suffix=".tmp",
                delete=False,
            ) as output:
                temporary_path = Path(output.name)
                writer = csv.DictWriter(output, fieldnames=CSV_FIELDS)
                writer.writeheader()
                writer.writerows(self.records)
            os.replace(temporary_path, CSV_PATH)
            return True
        except (OSError, csv.Error) as error:
            cleanup_error = ""
            if temporary_path is not None and temporary_path.exists():
                try:
                    temporary_path.unlink()
                except OSError as cleanup_failure:
                    cleanup_error = f"\n\nНе удалось удалить временный файл: {cleanup_failure}"
            messagebox.showerror(
                "Ошибка сохранения",
                f"Не удалось сохранить записи в файл:\n{CSV_PATH}\n\n{error}{cleanup_error}",
                parent=self.root,
            )
            return False

    def _load_records(self):
        if not CSV_PATH.exists():
            return
        try:
            with CSV_PATH.open("r", newline="", encoding="utf-8-sig") as source:
                reader = csv.DictReader(source)
                if reader.fieldnames is None or not set(CSV_FIELDS).issubset(reader.fieldnames):
                    raise ValueError("В CSV-файле отсутствуют необходимые столбцы.")
                loaded = []
                seen_ids = set()
                for row_number, row in enumerate(reader, start=2):
                    if not row or any(row.get(field) is None for field in CSV_FIELDS):
                        raise ValueError(f"Некорректная запись в строке {row_number}.")
                    row["doctor"] = LEGACY_DOCTOR_NAMES.get(row["doctor"], row["doctor"])
                    if row["status"] not in STATUSES:
                        raise ValueError(f"Некорректный статус в строке {row_number}.")
                    if not row["id"] or row["id"] in seen_ids:
                        raise ValueError(f"Отсутствует или повторяется идентификатор в строке {row_number}.")
                    self._parse_date(row["birth_date"], "рождения")
                    self._parse_date(row["appointment_date"], "приёма")
                    if row["specialty"] not in DOCTORS or row["doctor"] not in DOCTORS[row["specialty"]]:
                        raise ValueError(f"Некорректный врач в строке {row_number}.")
                    if row["time"] not in TIMES:
                        raise ValueError(f"Некорректное время в строке {row_number}.")
                    if row["visit_type"] not in ("Первичный", "Повторный"):
                        raise ValueError(f"Некорректный тип приёма в строке {row_number}.")
                    if row["format"] not in ("Очный", "Онлайн"):
                        raise ValueError(f"Некорректный формат в строке {row_number}.")
                    seen_ids.add(row["id"])
                    loaded.append({field: row[field] for field in CSV_FIELDS})
            self.records = loaded
        except (OSError, csv.Error, ValueError) as error:
            messagebox.showerror(
                "Ошибка загрузки",
                f"Не удалось загрузить сохранённые записи из файла:\n{CSV_PATH}\n\n{error}",
                parent=self.root,
            )


def main():
    root = tk.Tk()
    app = AppointmentApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
