#!/usr/bin/env python3

# Allow direct execution
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


from yt_dlp import YoutubeDL
from yt_dlp.extractor import YoutubeIE, YoutubeTabIE
from yt_dlp.extractor.youtube._base import YoutubeBaseInfoExtractor


class TestYoutubeMisc(unittest.TestCase):
    def test_youtube_extract(self):
        assertExtractId = lambda url, video_id: self.assertEqual(YoutubeIE.extract_id(url), video_id)
        assertExtractId('http://www.youtube.com/watch?&v=BaW_jenozKc', 'BaW_jenozKc')
        assertExtractId('https://www.youtube.com/watch?&v=BaW_jenozKc', 'BaW_jenozKc')
        assertExtractId('https://www.youtube.com/watch?feature=player_embedded&v=BaW_jenozKc', 'BaW_jenozKc')
        assertExtractId('https://www.youtube.com/watch_popup?v=BaW_jenozKc', 'BaW_jenozKc')
        assertExtractId('http://www.youtube.com/watch?v=BaW_jenozKcsharePLED17F32AD9753930', 'BaW_jenozKc')
        assertExtractId('BaW_jenozKc', 'BaW_jenozKc')

    def test_extract_relative_time(self):
        ert = YoutubeBaseInfoExtractor.extract_relative_time

        # Abbreviated forms must equal their long-form equivalents.
        self.assertEqual(ert('5d ago'), ert('5 days ago'))
        self.assertEqual(ert('1mo ago'), ert('1 month ago'))
        self.assertEqual(ert('2mo ago'), ert('2 months ago'))
        self.assertEqual(ert('1y ago'), ert('1 year ago'))
        self.assertEqual(ert('1yr ago'), ert('1 year ago'))
        self.assertEqual(ert('3w ago'), ert('3 weeks ago'))
        self.assertEqual(ert('3wk ago'), ert('3 weeks ago'))

        self.assertIsNotNone(ert('30s ago'))
        self.assertIsNotNone(ert('30sec ago'))
        self.assertIsNotNone(ert('10min ago'))
        self.assertIsNotNone(ert('5h ago'))
        self.assertIsNotNone(ert('5hr ago'))

        self.assertIsNotNone(ert('today'))
        self.assertIsNotNone(ert('yesterday'))
        self.assertIsNotNone(ert('now'))

        self.assertEqual(ert('5 days ago'), ert('5 day ago'))

        self.assertIsNotNone(ert('streamed 6 days ago'))
        self.assertIsNotNone(ert('5 seconds ago (edited)'))
        self.assertIsNotNone(ert('updated today'))
        self.assertIsNotNone(ert('8 yr ago'))

        self.assertIsNone(ert('not a date string'))
        self.assertIsNone(ert(''))

        # Small safety check to prevent "drift".
        for unit in YoutubeBaseInfoExtractor._RELATIVE_TIME_UNIT_MAP:
            self.assertIsNotNone(ert(f'1 {unit} ago'), f'unit {unit!r} did not parse')

    def test_channel_shorts_archive(self):
        channel_url = 'https://www.youtube.com/@channel/shorts'
        archived_id, new_id, retry_id = ('aaaaaaaaaaa', 'bbbbbbbbbbb', 'ccccccccccc')
        short_url = 'https://www.youtube.com/shorts/{}'
        data = {'contents': {'twoColumnBrowseResultsRenderer': {'tabs': [{'tabRenderer': {
            'title': 'Shorts', 'selected': True,
            'content': {'richGridRenderer': {'contents': [
                {'richItemRenderer': {'content': {'shortsLockupViewModel': {
                    'entityId': video_id,
                    'onTap': {'innertubeCommand': {'reelWatchEndpoint': {'videoId': video_id}}},
                }}}} for video_id in (archived_id, new_id, retry_id)
            ]}},
        }}]}}}

        def extract_video(ie, url):
            video_id = ie.extract_id(url)
            return {
                'id': video_id, 'title': video_id, 'url': 'https://example.com/video.mp4',
                'webpage_url': f'https://www.youtube.com/watch?v={video_id}',
            }

        downloads = []

        def download_video(_, filename, info_dict):
            video_id = info_dict['id']
            downloads.append(video_id)
            if video_id == retry_id and downloads.count(retry_id) == 1:
                return False, True
            Path(filename).write_bytes(b'video')
            return True, True

        with TemporaryDirectory() as directory:
            archive = Path(directory, 'shorts.txt')
            existing_url = f'https://youtu.be/{archived_id}?si=example'
            archive.write_text(existing_url, encoding='utf-8')
            options = {'quiet': True, 'outtmpl': str(Path(directory, '%(id)s.%(ext)s'))}
            with (
                patch.object(YoutubeDL, '_YOUTUBE_SHORTS_ARCHIVE', str(archive)),
                patch.object(YoutubeTabIE, '_extract_data', return_value=(data, {})) as extract_data,
                patch.object(YoutubeIE, '_real_extract', autospec=True, side_effect=extract_video),
                patch.object(YoutubeDL, 'dl', autospec=True, side_effect=download_video),
            ):
                with YoutubeDL(options) as ydl:
                    ydl.download([f'{channel_url}/?sort=p'])
                extract_data.assert_called_once_with(channel_url, '@channel/shorts')
                self.assertEqual(downloads, [new_id, retry_id])
                self.assertEqual(archive.read_text(encoding='utf-8').splitlines(), [existing_url, short_url.format(new_id)])

                legacy_archive = set()
                with YoutubeDL({
                    **options, 'simulate': True, 'force_write_download_archive': True, 'download_archive': legacy_archive,
                }) as ydl:
                    ydl.download([short_url.format(retry_id)])
                self.assertEqual(legacy_archive, {f'youtube {retry_id}'})
                self.assertEqual(archive.read_text(encoding='utf-8').splitlines(), [existing_url, short_url.format(new_id)])

                with YoutubeDL(options) as ydl:
                    ydl.download([channel_url])
                self.assertEqual(downloads, [new_id, retry_id, retry_id])
                self.assertEqual(archive.read_text(encoding='utf-8').splitlines(), [
                    existing_url, short_url.format(new_id), short_url.format(retry_id),
                ])


if __name__ == '__main__':
    unittest.main()
