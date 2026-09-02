import { BrowserRouter, Route, Routes } from 'react-router-dom';

import CharacterCreate from './pages/CharacterCreate';
import GameView from './pages/GameView';
import ModuleSelect from './pages/ModuleSelect';

export default function App(): JSX.Element {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<ModuleSelect />} />
        <Route path="/character-create" element={<CharacterCreate />} />
        <Route path="/game" element={<GameView />} />
      </Routes>
    </BrowserRouter>
  );
}
