import flet as ft
from app.views import users_view

users_view.api.me = lambda token: {
    "user": {
        "id": "admin-1",
        "username": "demo_admin",
        "display_name": "Demo Admin",
    },
    "roles": ["Admin"],
    "permissions": ["user:read", "user:create"],
}
users_view.api.list_roles = lambda token: [{"id": "admin", "name": "Admin"}]
users_view.api.list_users = lambda token: [
    {
        "id": "admin-1",
        "username": "demo_admin",
        "display_name": "Demo Admin",
        "email": "d***@example.test",
        "roles": ["Admin"],
        "is_active": True,
    }
]


def main(page: ft.Page):
    page.title = "Flet tab rendering probe"
    page.add(
        ft.Column(
            [
                ft.Text("Basic tab control"),
                ft.Tabs(
                    length=2,
                    expand=True,
                    content=ft.Column(
                        [
                            ft.TabBar(
                                tabs=[
                                    ft.Tab(label="First"),
                                    ft.Tab(label="Second"),
                                ]
                            ),
                            ft.TabBarView(
                                expand=True,
                                controls=[
                                    ft.Container(
                                        content=ft.Text("BASIC FIRST CONTENT"),
                                        bgcolor="#ffcc00",
                                    ),
                                    ft.Container(
                                        content=ft.Text("BASIC SECOND CONTENT"),
                                        bgcolor="#00ccff",
                                    ),
                                ],
                            ),
                        ],
                        expand=True,
                    ),
                ),
                users_view.build_users_view(
                    {"token": "test-token"}, lambda route: None
                ),
            ],
            expand=True,
        )
    )


ft.run(main)
