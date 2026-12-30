import unittest

from app import app


class GamePageTests(unittest.TestCase):
    def test_lobby_links_open_playable_pages_with_styles_and_return_link(self):
        client = app.test_client()
        with client.get('/') as lobby:
            body = lobby.get_data(as_text=True)
        for path, title in (('/connect4', '四連棋'), ('/reversi', '黑白棋'),
                            ('/sudoku', '數獨'), ('/sokoban', '推箱子')):
            with self.subTest(path=path):
                self.assertIn(f'href="{path}"', body)
                with client.get(path) as page:
                    self.assertEqual(page.status_code, 200)
                    html = page.get_data(as_text=True)
                    self.assertIn(f'<h1>{title}</h1>', html)
                    self.assertIn('href="/"', html)
                    self.assertIn('href="/static/board-games.css"', html)
        with client.get('/static/board-games.css') as stylesheet:
            self.assertEqual(stylesheet.status_code, 200)
            self.assertEqual(stylesheet.mimetype, 'text/css')
